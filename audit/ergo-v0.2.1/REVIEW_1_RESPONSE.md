# Response to Ergo's first-pass review of v0.2.1

Ergo's review was static (no scripts run, no hashes checked, no rendering, no assistive technology) and found no critical or high findings. Each finding was re-checked against the files before changing anything. The package files `00`–`04` in this folder are a snapshot of commit `4828cdc` and were not regenerated; this file and the branch history carry the follow-up.

| ID | Sev. | Checked | Result | Change |
|---|---|---|---|---|
| M1 | Medium | Confirmed by reading `make_svgs.py`: text-mode write plus hash over `svg.encode()`. On Windows a text write converts `\n` to `\r\n`, so the manifest would not match. | Valid. Not reproduced on Windows (no Windows here). | Script rewritten: one UTF-8 serialization, binary writes, hash over the written bytes, LF manifest, UTF-8 JSON read, XML escaping (tested with `&`, quotes, `<`, `>`; output parses as XML). `.gitattributes` in `design-system/v0.2.1/` pins LF for `svg/clean-source/*` (`git check-attr` shows `eol: lf`). Output byte-identical (same 4 hashes, no CR bytes). **Open:** generation/verification on Windows and macOS not run; Ergo's closing condition is not met. |
| M2 | Medium (prerequisite) | Computed: `#D9C9B1` on ivory `#FAF6EE` = 1.51:1; on white 1.62:1. | Valid. No control exists yet, so no current violation. | `tokens.css` comment and design-system.md 6b: `--line` is decorative; a 3:1 control-border token must be defined and verified in all states before forms. No token added yet. |
| B1 | Low | Root README, v0.2.1 README and CHANGELOG said "current". | Valid. | Relabelled as candidate on branch/PR #1, pending approval. To be relabelled after merge. |
| B2 | Low | `CHANGELOG.md` used `v0.1/`; README history used the sandbox folder name; `AUDIT_RESPONSE.md` L1 told readers to remove `<metadata>`. | Valid. | Paths fixed to `../v0.1/`, `../v0.2/`; L1 marked historical and superseded. v0.2 historical files untouched. |
| B3 | Low | 7 products in 3 columns gives 3+3+1; mobile 2 columns with 3 or 5 gives a lone card. | Valid. | Rule rewritten as a proposal pending the owner: incomplete last rows allowed on collections (left-aligned); on mobile an odd final card spans two columns; the no-orphan rule covers the desktop Home row only. Wireframes unchanged. |
| B4 | Low | Filters work per line; script ends with `echo`. | Valid. | Limits written in the script header and design-system.md 6e; always exits 0, not a CI gate. No parser added. |

Re-tests after the changes: SHA256 verification from the repository root passes; regeneration is byte-identical; `motion-check.sh` still runs; reference check on v0.2.1 docs: 61 refs, 0 unresolved. Not run: anything on Windows/macOS, rendering, assistive technology.
