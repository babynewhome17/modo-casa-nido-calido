"""Minimal READ-ONLY client for the CJdropshipping API (Python standard library only).

Safety properties (enforced in code, not just documented):
  * Credentials can only be sent to CJ's official API host. The base URL is fixed; the only
    exception is a loopback (127.0.0.1 / localhost) plain-HTTP mock server, which can only be
    enabled from Python test code (never from the command line or a config file).
  * HTTP redirects are blocked, so a redirect can never forward the access token elsewhere.
  * Only a fixed whitelist of endpoints can be called. There is no code path for importing
    products, creating or paying orders, touching Shopify or changing stock.
  * The API key / access token are never written to disk, never logged and are scrubbed from
    every message this module raises or logs.
  * Local points budget (CJ charges "points" per call) and a hard floor of 1.1 s between calls
    (CJ free accounts: 1 request/second). The floor cannot be lowered in production.
  * An HTTP 2xx answer whose body is not a JSON object (HTML, empty, not UTF-8, a list...) is raised as
    InvalidResponse and counted as outcome `invalid_body`; it is never recorded as a success.
  * The answer envelope must say, unambiguously, that CJ succeeded: `code` must be the INTEGER 200 or `result`
    must be the boolean True, and neither may contradict the other. {} , {"message": "maintenance"},
    {"code": null}, {"code": "200"}, {"code": 200.0}, {"result": null}, {"result": "true"} and
    {"code": 200, "result": null} are raised as InvalidResponse and counted as `unstructured_body`, never as a
    success. CJ's public docs show `code` (integer) and `result` (boolean) in its answers; if the real service
    sent them in another form, the tool stops at authentication (which costs 0 points) instead of misreading data.
  * ABSOLUTE_MAX_POINTS (3500) is a ceiling of this code, not a default: a client cannot be built with a larger
    local budget, whatever the config file or --max-points say.
  * points_used is a conservative LOCAL ESTIMATE, not CJ's meter. Every attempt that is sent is counted at
    its documented cost and is NEVER refunded (attempts CJ rejected, or that failed, stay counted: CJ's docs do
    not say whether they consume points). Requests attempted and points charged are different things.
    CJ's own meter is the top-level `pointsInfo` of its responses (kept, validated, in points_summary()).
    `remaining` is used only if it is valid AND belongs to the immediately preceding answer.

Endpoint facts come from CJ's public developer docs (checked 2026-12-03):
  auth    POST authentication/getAccessToken        body {"apiKey": ...}
  list    GET  product/listV2                       50 points / call
  stock   GET  product/stock/getInventoryByPid      10 points / call
  stock   GET  product/stock/queryByVid             10 points / call (per-warehouse stock of one variant)
  freight POST logistic/freightCalculate            10 points / call (calculation only)
"""
from __future__ import annotations

import json
import logging
import math
import os
import time
from collections import Counter
import urllib.error
import urllib.parse
import urllib.request

OFFICIAL_BASE_URL = "https://developers.cjdropshipping.com/api2.0/v1"
DEFAULT_BASE_URL = OFFICIAL_BASE_URL
MIN_INTERVAL_PRODUCTION = 1.1
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


MAX_MIN_INTERVAL_SECONDS = 3600   # sanity bound of this tool (one hour between calls), NOT a CJ rule


def _describe_number(value):
    """A short description of a rejected value that cannot itself raise (repr() of a huge int can)."""
    if isinstance(value, int) and not isinstance(value, bool) and value.bit_length() > 64:
        return f"an integer of {value.bit_length()} bits"
    return f"{value!r} ({type(value).__name__})"


def validate_min_interval(value):
    """The pacing interval in seconds: a finite number (int or float) from 0 to MAX_MIN_INTERVAL_SECONDS. Anything
    else (NaN, +/-inf, booleans, text, None, lists, objects, negative numbers, huge integers or floats above the
    bound) raises ValueError and nothing else: the checks only COMPARE (Python compares ints and floats exactly), so
    no value can overflow, and NaN, which makes every comparison false, is refused explicitly. Never coerced. The
    value is returned unchanged; the production floor (1.1 s) is applied by CJClient."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"min_interval must be a number from 0 to {MAX_MIN_INTERVAL_SECONDS} seconds; "
                         f"got {_describe_number(value)}")
    if isinstance(value, float) and value != value:                 # NaN
        raise ValueError(f"min_interval must be a number from 0 to {MAX_MIN_INTERVAL_SECONDS} seconds; got NaN")
    if not 0 <= value <= MAX_MIN_INTERVAL_SECONDS:                  # also False for +/-inf and for huge integers
        raise ValueError(f"min_interval must be a number from 0 to {MAX_MIN_INTERVAL_SECONDS} seconds; "
                         f"got {_describe_number(value)}")
    return value

# Points per call, from CJ "API Points Resource Rules". Endpoints not listed there cost 0.
ABSOLUTE_MAX_POINTS = 3500   # ceiling of this code: config and --max-points may only choose LOWER values
POINT_COST = {
    "product/listV2": 50,
    "product/stock/getInventoryByPid": 10,
    "product/stock/queryByVid": 10,
    "logistic/freightCalculate": 10,
}

# The ONLY calls this tool can make. All are reads or pure calculations.
ALLOWED = {
    ("POST", "authentication/getAccessToken"),
    ("GET", "product/getCategory"),
    ("GET", "product/listV2"),
    ("GET", "product/stock/getInventoryByPid"),
    ("GET", "product/stock/queryByVid"),
    ("POST", "logistic/freightCalculate"),
}

log = logging.getLogger("cj")


class CJError(Exception):
    """Any API / network failure (message is already scrubbed of secrets)."""


class CJGlobalError(CJError):
    """A failure that affects the whole session or connection (rejected credentials, network, rate limit,
    persistent server errors, a blocked redirect, a request outside the whitelist, an API code that means
    'invalid key/token', 'too many requests', 'quota used up' or 'insufficient points'). The extraction must
    STOP: continuing with other categories would only repeat it or could make it worse."""


# CLASSIFICATION OF CJ's API ERROR CODES. Source: CJ's "Appendix 1: Global Error Codes" (consulted 2026-12-03).
# The table is "global" in the sense of shared by all endpoints; it does not mark which codes stay inside one
# request, so the three groups below are this tool's reading of each documented message, kept deliberately small:
#   * REQUEST_SPECIFIC: the documented message is about the specific input or object of THIS request, so the
#     session is fine and the rest of the run may continue (CJRequestRejected).
#   * DOCUMENTED_SESSION: documented, and about the account, credentials, quota, rate, availability or the shape
#     of our requests: it affects everything (CJGlobalError).
#   * anything else (codes not in the table, codes of endpoints this tool does not use, a missing or malformed
#     code): NOT classified. It is never assumed to be harmless: the whole run stops (CJGlobalError).
# 1601000 is "User not found" (check e-mail, API key, store authorization): an ACCOUNT problem, not a category one.
REQUEST_SPECIFIC_API_CODES = frozenset({
    "1600300",    # Param error
    "1602000",    # Variant not found
    "1602001",    # Product not found
    "1602002",    # Product has been removed from shelves
    "1602003",    # Variant has been removed from shelves
})
DOCUMENTED_SESSION_API_CODES = frozenset(
    {"1600000", "1600030", "1600031", "1600100", "1600101", "1600200", "1600201", "1600301", "1601000",
     "16900202", "16900203", "16900204", "16900205", "16900403", "16900500"}
    | {str(c) for c in range(1600001, 1600015)})


def classify_api_code(code):
    """'request' (documented, specific to one request), 'global' (documented, session/account-level) or
    'unknown' (not classified: treated as global). Only int or str codes are considered, with nothing
    converted: 1600300.0, True, None, lists, '1600300x' and the like are 'unknown'."""
    if isinstance(code, bool) or not isinstance(code, (int, str)):
        return "unknown"
    key = str(code).strip()
    if key in REQUEST_SPECIFIC_API_CODES:
        return "request"
    if key in DOCUMENTED_SESSION_API_CODES:
        return "global"
    return "unknown"


def _api_error(text, status, code):
    kind = classify_api_code(code)
    if kind == "request":
        return CJRequestRejected(text, status=status, code=code)
    if kind == "global":
        return CJGlobalError(text)
    return CJGlobalError(f"{text} (code not classified by this tool: stopping the whole run instead of assuming "
                         "the problem is limited to this request)")


class CJRequestRejected(CJError):
    """CJ refused THIS request (HTTP 4xx other than 401/403/429, or an API error code that is not session-wide)
    while the session itself is fine. It may be isolated to the category that asked for it."""

    def __init__(self, message, status=None, code=None):
        super().__init__(message)
        self.status, self.code = status, code


class InvalidResponse(CJError):
    """CJ (or something answering in its place: a proxy, a captive portal, a maintenance page) replied with a
    success status (HTTP 2xx) but the body is not a JSON object: empty, not JSON, not UTF-8, or JSON of another
    kind (list, text, number...), or a JSON object with neither `code` nor `result`. It is NEVER recorded as a
    success. Not retried (a retry would be charged
    again in the local estimate). It is not a session-wide failure by itself: the extractor may isolate it to the
    category that asked for it, exactly as it already did when this situation reached it as `data = None`."""


class PointsExhausted(CJError):
    """CJ answered HTTP 429 'Insufficient API points'. Stop; do not hammer the API."""


class BudgetReached(CJError):
    """The local max_points budget would be exceeded by the next call."""


class ServerPointsLow(BudgetReached):
    """CJ's own `pointsInfo.remaining` (as last reported) is lower than the cost of the next call.
    The call is not sent: CJ would reject it, and CJ's docs do not say whether a rejected call is charged."""


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


POINTS_INFO_MAX_VALUE = 10 ** 12   # sanity bound of this tool for any pointsInfo number, NOT a CJ rule


def _value_text(v):
    """repr() of a value for a message, without ever raising (repr of an integer of thousands of digits can)."""
    if isinstance(v, int) and not isinstance(v, bool) and v.bit_length() > 64:
        return f"an integer of {v.bit_length()} bits"
    return repr(v)


def check_points_info(info):
    """Strict validation of CJ's documented pointsInfo {usedToday, remaining, total}. Returns (ok, problems).
    Anything that does not meet every rule is IGNORED (never partially used): the server balance then stays
    UNKNOWN, it is never read as 0 or guessed. Each field must be a (non-boolean) int or float from 0 to
    POINTS_INFO_MAX_VALUE. The checks only COMPARE, so no value can raise: math.isfinite(10**400) raised
    OverflowError (Python converts the int to float), NaN fails every comparison and +/-inf is outside the range.
    The bound is a sanity limit of this tool; the documentation of CJ states none."""
    if not isinstance(info, dict):
        return False, [f"pointsInfo is not an object: {_value_text(info)}"]
    problems = []
    for key in ("usedToday", "remaining", "total"):
        if key not in info:
            problems.append(f"{key} is missing")
        elif not (_is_number(info[key]) and 0 <= info[key] <= POINTS_INFO_MAX_VALUE):
            problems.append(f"{key} is not a finite non-negative number up to {POINTS_INFO_MAX_VALUE}: "
                            f"{_value_text(info[key])}")
    if not problems:
        if info["remaining"] > info["total"]:
            problems.append("remaining is greater than total")
        if info["usedToday"] > info["total"]:
            problems.append("usedToday is greater than total")
    return not problems, problems


def validate_base_url(url, allow_test_server=False):
    """Return the normalised base URL, or raise. Credentials must never go to another host."""
    clean = url.rstrip("/")
    if clean == OFFICIAL_BASE_URL:
        return clean
    parsed = urllib.parse.urlparse(clean)
    if allow_test_server and parsed.scheme == "http" and parsed.hostname in LOOPBACK_HOSTS:
        return clean
    raise CJError("Refusing to send credentials to a non-official server. Only "
                  f"{OFFICIAL_BASE_URL} is allowed.")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow redirects: urllib would forward the CJ-Access-Token header to the new host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Redactor:
    """Replaces known secret strings in any text."""

    def __init__(self):
        self._secrets = set()

    def add(self, secret):
        if secret and len(secret) >= 6:
            self._secrets.add(secret)

    def __call__(self, text):
        text = str(text)
        for s in self._secrets:
            text = text.replace(s, "[REDACTED]")
        return text


class RedactingFilter(logging.Filter):
    def __init__(self, redactor):
        super().__init__()
        self.redactor = redactor

    def filter(self, record):
        record.msg = self.redactor(record.getMessage())
        record.args = ()
        return True


def _envelope_problem(payload):
    """'' when the envelope of an HTTP 2xx JSON object clearly says success, otherwise why it does not.
    Success = `code` is the integer 200 (not a bool, a float, a string or null) or `result` is the boolean True,
    and a key that is present must itself be valid: {"code": 200, "result": null} is ambiguous, not a success.
    (result False and integer codes other than 200 are handled before this check as API errors.)"""
    has_code, has_result = "code" in payload, "result" in payload
    if not has_code and not has_result:
        return "a JSON object with neither `code` nor `result`"
    code, result = payload.get("code"), payload.get("result")
    code_ok = type(code) is int and code == 200
    result_ok = result is True
    if has_code and not code_ok:
        return f"`code` is {code!r} ({type(code).__name__}), not the integer 200"
    if has_result and not result_ok:
        return f"`result` is {result!r} ({type(result).__name__}), not the boolean true"
    return ""


class CJClient:
    def __init__(self, api_key, base_url=OFFICIAL_BASE_URL, min_interval=MIN_INTERVAL_PRODUCTION,
                 max_points=None, timeout=30, max_retries=5, redactor=None, sleep=time.sleep,
                 allow_test_server=False):
        min_interval = validate_min_interval(min_interval)
        if max_points is None:
            max_points = ABSOLUTE_MAX_POINTS
        if (not isinstance(max_points, int) or isinstance(max_points, bool) or max_points < 0
                or max_points > ABSOLUTE_MAX_POINTS):
            raise ValueError(f"max_points must be an integer between 0 and {ABSOLUTE_MAX_POINTS} (the absolute "
                             f"ceiling of this tool); got {max_points!r}")
        self.base_url = validate_base_url(base_url, allow_test_server)
        self.redact = redactor or Redactor()
        self.redact.add(api_key)
        self._api_key = api_key
        self._token = None
        # Production floor: the pacing protection cannot be configured away.
        self.min_interval = min_interval if allow_test_server else max(min_interval, MIN_INTERVAL_PRODUCTION)
        if not allow_test_server and min_interval < MIN_INTERVAL_PRODUCTION:
            log.warning("min_interval_seconds=%s is below CJ's 1 request/second limit; using %s.",
                        min_interval, MIN_INTERVAL_PRODUCTION)
        self.max_points = max_points
        self.timeout = timeout
        self.max_retries = max_retries
        self._sleep = sleep
        # Test mode (loopback mock server only): never use a system proxy, so nothing can be relayed elsewhere.
        # Production mode keeps urllib's normal behaviour (system/environment proxy), as any urllib program does.
        handlers = [urllib.request.ProxyHandler({})] if allow_test_server else []
        self._opener = urllib.request.build_opener(*handlers, _NoRedirect())
        self._last_call = 0.0
        self.points_used = 0   # conservative LOCAL estimate of potentially billable points, not CJ's own meter
        self.calls = 0
        # CJ's own meter, as reported in the top-level `pointsInfo` of responses (see points_summary()).
        self.responses_seen = 0
        self.points_info_valid = 0
        self.points_info_missing = 0
        self.points_info_invalid = 0
        self.points_info_invalid_samples = []   # first few invalid ones, exactly as received
        self.points_info_first = None    # {"info": raw dict as received, "call": n, "local": points_used then}
        self.points_info_last = None
        self.server_remaining = None     # `remaining` of the PRECEDING attempt's answer only; else None (unknown)
        self.outcomes = Counter()        # attempts by outcome (a request count, NOT points charged by CJ)
        self.points_by_outcome = Counter()   # local estimate of points attributed to each outcome

    # -- public API ---------------------------------------------------------
    def authenticate(self):
        data = self._call("POST", "authentication/getAccessToken", body={"apiKey": self._api_key}, auth=False)
        if not isinstance(data, dict):
            raise CJGlobalError("Authentication failed: no access token in the response (its `data` is not an "
                                "object). Check the API key.")
        token = data.get("accessToken")
        if not (isinstance(token, str) and token.strip()):
            raise CJGlobalError("Authentication failed: no access token in the response. Check the API key.")
        self._token = token
        self.redact.add(token)
        refresh = data.get("refreshToken")
        if isinstance(refresh, str):
            self.redact.add(refresh)
        log.info("Authenticated (token held in memory only).")

    def get(self, path, params=None):
        return self._call("GET", path, params=params)

    def post(self, path, body):
        return self._call("POST", path, body=body)

    # -- pointsInfo (CJ's own points meter) -------------------------------------
    def _record_points_info(self, payload):
        """CJ docs: responses carry a top-level `pointsInfo` {usedToday, remaining, total}, a sibling of
        `code` (also on the HTTP 429 body). Each answer is classified: valid (kept exactly as received),
        missing (nothing is assumed) or invalid (ignored, warned about, kept only as a sample). The balance
        reported by the server is known ONLY after a valid answer and only until the next attempt."""
        self.responses_seen += 1
        if not isinstance(payload, dict) or "pointsInfo" not in payload:
            self.points_info_missing += 1
            return
        info = payload["pointsInfo"]
        ok, problems = check_points_info(info)
        if not ok:
            self.points_info_invalid += 1
            if len(self.points_info_invalid_samples) < 5:
                self.points_info_invalid_samples.append({"call": self.calls, "problems": problems, "raw": info})
            if self.points_info_invalid <= 3:
                log.warning("Ignoring invalid pointsInfo from CJ (%s); the server balance is treated as UNKNOWN "
                            "and only the local estimate limits this run.", "; ".join(problems))
            return
        self.points_info_valid += 1
        snap = {"info": dict(info), "call": self.calls, "local": self.points_used}
        if self.points_info_first is None:
            self.points_info_first = snap
        self.points_info_last = snap
        self.server_remaining = info["remaining"]

    def _note(self, outcome, cost):
        self.outcomes[outcome] += 1
        self.points_by_outcome[outcome] += cost

    def points_summary(self):
        """Local ESTIMATE vs what CJ's own meter reported. Never guesses: with no valid pointsInfo the
        CJ-side fields are None and the budget is 'local only'."""
        first, last = self.points_info_first, self.points_info_last
        server_change = local_change = difference = direction = exceeds = None
        if first is not None and last is not None and first is not last:
            server_change = last["info"]["usedToday"] - first["info"]["usedToday"]
            local_change = last["local"] - first["local"]
            difference = server_change - local_change
            direction = "server_greater" if difference > 0 else "local_greater" if difference < 0 else "equal"
            exceeds = difference > 0
        if self.points_info_valid:
            verification = "local_and_cj_reported"
        elif self.points_info_invalid:
            verification = "local_only_pointsinfo_invalid"
        else:
            verification = "local_only_no_pointsinfo"
        return {
            "requests": {"attempted": self.calls, "by_outcome": dict(self.outcomes),
                         "note": "A COUNT OF REQUESTS SENT (retries included, authentication included). It is not "
                                 "a count of points charged by CJ."},
            "points_local_estimate": {"total": self.points_used, "by_outcome": dict(self.points_by_outcome),
                                      "note": "ESTIMATE made by this tool: each attempt sent is counted at its "
                                              "documented cost and never refunded, including attempts CJ rejected "
                                              "or that failed. CJ does not confirm that it charges those."},
            "local_estimate_total": self.points_used,
            "budget_verification": verification,
            "responses_seen": self.responses_seen,
            "responses_with_valid_points_info": self.points_info_valid,
            "responses_without_points_info": self.points_info_missing,
            "responses_with_invalid_points_info": self.points_info_invalid,
            "points_info_invalid_samples": self.points_info_invalid_samples,
            "points_info_first": first["info"] if first else None,
            "points_info_last": last["info"] if last else None,
            "server_remaining_last_numeric": self.server_remaining,
            "server_used_today_change_first_to_last": server_change,
            "local_estimate_change_first_to_last": local_change,
            "difference_server_minus_local": difference,
            "discrepancy_direction": direction,
            "server_change_exceeds_local_change": exceeds,
            "notes": [
                "CONFIRMED BY CJ (copied as received): only the valid pointsInfo fields above.",
                "ESTIMATE: everything under points_local_estimate / local_estimate_total.",
                "CJ's per-call billing is not documented: this tool does not confirm what CJ charges for any attempt.",
                "server_greater: the local counter under-counted OR another process/tool used the same account; "
                "this tool cannot tell which. local_greater: expected if CJ does not charge rejected/lost attempts "
                "or counts differently; it is not proof of anything.",
                "The local max_points limit is always enforced; pointsInfo never raises it.",
            ],
        }

    # -- internals ----------------------------------------------------------
    def _throttle(self):
        wait = self._last_call + self.min_interval - time.monotonic()
        if wait > 0:
            self._sleep(wait)
        self._last_call = time.monotonic()

    def _call(self, method, path, params=None, body=None, auth=True):
        if (method, path) not in ALLOWED:
            raise CJGlobalError(f"Blocked: {method} {path} is not in this read-only tool's whitelist.")
        cost = POINT_COST.get(path, 0)
        if auth and not self._token:
            raise CJGlobalError("Not authenticated.")

        url = f"{self.base_url}/{path}"
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if auth:
            headers["CJ-Access-Token"] = self._token

        attempt = 0
        while True:
            # The local budget is a ceiling on POTENTIALLY BILLABLE requests: the cost is reserved before EVERY
            # attempt (retries included) and NEVER given back. CJ's docs do not say whether rejected or failed
            # attempts consume points, so none is assumed free.
            if cost and self.points_used + cost > self.max_points:
                raise BudgetReached(f"Local points budget reached ({self.points_used}/{self.max_points}).")
            if cost and self.server_remaining is not None and self.server_remaining < cost:
                raise ServerPointsLow(f"CJ reports {self.server_remaining} points remaining (pointsInfo), "
                                      f"fewer than the {cost} this call needs; not sending it.")
            self._throttle()
            self.server_remaining = None     # only the answer to THIS attempt may set it again
            self.calls += 1
            self.points_used += cost
            try:
                req = urllib.request.Request(url, data=data, headers=headers, method=method)
                with self._opener.open(req, timeout=self.timeout) as resp:
                    status, raw = resp.status, resp.read()
            except urllib.error.HTTPError as exc:
                try:
                    status, raw = exc.code, exc.read()
                finally:
                    # An HTTPError owns an open response; close it explicitly (also when read() fails) instead of
                    # leaving it to the garbage collector (ResourceWarning on newer Pythons). Best effort only.
                    try:
                        exc.close()
                    except Exception:
                        pass
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                self._note("network_error", cost)
                attempt += 1
                if attempt > self.max_retries:
                    raise CJGlobalError(self.redact(f"Network error after {attempt} attempts: {type(exc).__name__}"))
                self._backoff(attempt, f"network error {type(exc).__name__}")
                continue

            if 300 <= status < 400:
                self._note("redirect_blocked", cost)
                raise CJGlobalError(f"Blocked an HTTP {status} redirect from the API (credentials are never "
                              "forwarded to another address).")
            body_is_json = True
            try:
                payload = json.loads(raw.decode("utf-8"))
            except ValueError:          # empty body, not JSON, or not UTF-8 (UnicodeDecodeError is a ValueError)
                payload, body_is_json = {}, False
            self._record_points_info(payload)
            message = str(payload.get("message", "")) if isinstance(payload, dict) else ""
            code = payload.get("code") if isinstance(payload, dict) else None

            if status == 429:
                self._note("http_429", cost)
                if "insufficient api points" in (message + raw.decode("utf-8", "ignore")).lower():
                    raise PointsExhausted(self.redact(message or "Insufficient API points"))
                attempt += 1
                if attempt > self.max_retries:
                    raise CJGlobalError("Rate limited (HTTP 429) too many times; try again later.")
                self._backoff(attempt, "HTTP 429 rate limit")
                continue
            if status >= 500 or code == 1600000:
                self._note("server_error", cost)
                attempt += 1
                if attempt > self.max_retries:
                    raise CJGlobalError(self.redact(f"Server error (HTTP {status}, code {code}) after {attempt} attempts."))
                self._backoff(attempt, f"server error {status}/{code}")
                continue
            if status in (401, 403):
                self._note("http_auth_rejected", cost)
                raise CJGlobalError("Request rejected (HTTP %d). The API key or token may be invalid or expired." % status)
            if status >= 400:
                self._note("http_4xx_rejected", cost)
                raise _api_error(self.redact(f"HTTP {status}: {message}"), status, code)
            if isinstance(payload, dict) and (payload.get("result") is False or code not in (200, None)):
                self._note("api_error_http200", cost)
                raise _api_error(self.redact(f"API error code {code}: {message}"), status, code)

            if not body_is_json or not isinstance(payload, dict):
                # HTTP 2xx whose body is not a JSON object: an INVALID response, never a success.
                self._note("invalid_body", cost)
                kind = "not valid JSON (or empty)" if not body_is_json else f"JSON {type(payload).__name__}, not an object"
                raise InvalidResponse(self.redact(f"HTTP {status} answer with a body that is {kind}: "
                                                  "it was not recorded as a success."))
            problem = _envelope_problem(payload)
            if problem:
                # Nothing in the envelope says, unambiguously, that CJ succeeded.
                self._note("unstructured_body", cost)
                raise InvalidResponse(self.redact(f"HTTP {status} answer: {problem} (keys: " +
                                                  ", ".join(sorted(map(str, payload))[:8]) +
                                                  "): it was not recorded as a success."))
            self._note("success", cost)
            return payload.get("data")

    def _backoff(self, attempt, why):
        delay = min(2 ** attempt, 60)
        log.warning("Retry %d/%d in %ds (%s)", attempt, self.max_retries, delay, why)
        self._sleep(delay)


def get_api_key():
    """API key from env var CJ_API_KEY, otherwise a hidden prompt. Never echoed or stored."""
    key = os.environ.get("CJ_API_KEY", "").strip()
    if key:
        return key
    import getpass
    key = getpass.getpass("CJ API key (input is hidden, never saved): ").strip()
    if not key:
        raise CJError("No API key provided.")
    return key
