# CASA MODE — PROJECT CONTEXT
**Project:** CASA MODE — CitlaLiving (provisional)  
**Document:** CONTEXTO.md  
**Purpose:** Shared project memory and continuity between AI assistants  
**Last updated:** December 3, 2026  
**Status:** Active development

---

## 1. PROJECT OVERVIEW

CASA MODE is an ecommerce project focused on the US home goods market.

- **Market:** United States
- **Store language:** English
- **Currency:** USD
- **Operations:** Based in Mexico
- **Business model:** Dropshipping, subject to supplier and fulfillment validation
- **Platform:** Shopify (not yet built)
- **Brand name:** CitlaLiving (provisional; not cleared or approved)
- **Internal project name:** CASA MODE

The objective is to launch a small, carefully curated home goods store during December 2026.

The project prioritizes genuine product quality, customer satisfaction and reliable fulfillment over high sales volume or maximizing margins.

## 2. AI TEAM — ROLES AND RESPONSIBILITIES

Each AI has a distinct responsibility. These roles should not overlap unnecessarily.

### Claude — Lead Developer and Implementation

Primary responsibilities:
- Lead technical implementation and development.
- Build and maintain project files, prototypes and design-system documentation.
- Implement approved changes.
- Maintain the GitHub repository structure.
- Document changes, commits and technical decisions.
- Report implementation limitations and technical risks.

Claude should not independently approve major business decisions, supplier selection, spending or brand clearance.

### Ergo — Independent Technical Reviewer and Auditor

Primary responsibilities:
- Independently review Claude's implementation and deliverables.
- Identify bugs, inconsistencies, accessibility problems and technical risks.
- Verify whether requirements have actually been met.
- Challenge assumptions and point out weaknesses.
- Provide objective findings and actionable recommendations.
- Review changes without unnecessarily redesigning or rebuilding working components.

Ergo is an independent reviewer, not the lead developer. It should not modify or approve major project decisions without authorization.

### ChatGPT — Strategy, Research and Project Coordination

Primary responsibilities:
- Business strategy and project coordination.
- Product sourcing research and validation.
- Supplier evaluation and risk assessment.
- Product quality, shipping, returns and fulfillment analysis.
- Commercial viability, costs and financial calculations.
- Independent review of deliverables and recommendations.
- Coordinate tasks between Claude, Ergo and the user.
- Help maintain consistency between business objectives and technical implementation.

Ergo has resumed its role as independent technical reviewer (it was temporarily unavailable earlier in December 2026). ChatGPT continues with strategy, research and coordination, and may give additional independent review. Responsibilities are unchanged.

### User — Project Owner and Final Decision-Maker

The user retains final authority over:
- Business decisions.
- Product selection and approval.
- Spending and capital allocation.
- Brand identity and naming.
- Major design and technical direction.
- Launch decisions.

AI recommendations are not approvals. No AI should assume authorization to spend money or make irreversible business decisions.

## 3. SHARED WORKING RULES

1. GitHub is the shared persistent source of truth for project documentation, decisions and deliverables.
2. Do not rely exclusively on conversation memory.
3. Before starting a task, review the relevant project files and current state.
4. Do not assume that another AI has completed, reviewed or approved something without documented evidence.
5. Distinguish clearly between:
   - Verified facts
   - Assumptions
   - Recommendations
   - Pending decisions
6. Never invent supplier information, product specifications, reviews, certifications, prices, stock, shipping times or policies.
7. Preserve previous versions and document significant changes.
8. Do not overwrite unrelated files or make broad changes outside the assigned scope.
9. Do not claim tests, commits or verifications that were not actually performed.
10. Ask the user before major decisions, spending or irreversible changes.

## 4. BUSINESS OBJECTIVES AND CONSTRAINTS

### Launch

Target: December 2026.

The goal is to launch with **3–5 fully validated products**, not a large catalog.

Research universe: approximately 15–20 candidates.

The initial catalog should be small, curated and supported by real evidence.

### Product categories

Potential categories:
- Lighting
- Furniture
- Storage and organization
- Kitchen and dining
- Bathroom
- Home decor

Only categories with real, validated products should appear in the public navigation.

### Product validation requirements

Evaluate each candidate based on:
- Product quality and materials.
- Supplier reliability and legitimacy.
- Real customer review evidence.
- Product specifications and consistency.
- Stock availability.
- Shipping origin, cost and delivery estimates.
- Returns and refund conditions.
- Packaging and potential damage.
- Compliance and applicable requirements.
- Total costs and realistic selling economics.

Do not select products simply because they are cheap, viral or have attractive margins.

### Capital

- Initial operating capital target: MXN $10,000.
- Maximum backup capital available: MXN $20,000.
- Avoid committing the full amount before product validation.

## 5. BRAND AND DESIGN DIRECTION

Current provisional identity:

**CASA MODE — CitlaLiving**

The name is not professionally cleared or approved. Do not purchase domains, invest in packaging or treat it as a final trademark until clearance is complete.

Visual direction:
- Warm, contemporary and editorial.
- Elegant, aspirational and welcoming.
- Restrained use of decorative elements.
- Consistent brand identity with flexible seasonal and category atmospheres.
- Real product photography and verified product information.

The current design system is documented separately. Do not initiate another broad redesign without a specific reason.

The eight-point star is a conceptual graphic, not an approved final brand mark.

## 6. CURRENT PROJECT STATUS

### Design system
- v0.1 and v0.2 preserved as separate historical versions (`design-system/v0.1/`, `design-system/v0.2/`).
- v0.2.1 is the current design-system version (`design-system/v0.2.1/`), **merged into `main`** via PR #1 (merge commit `49a502e`) with the project owner's approval, as working documentation: visual system and low-fidelity wireframes, not a store or a theme.
- `tokens.css` contains semantic color, typography, spacing and motion tokens.
- `wireframes.html` contains low-fidelity Home, Collection, Product and Cart layouts.
- Four conceptual star variants have documented paths and colors in `star-paths.json`.
- `make_svgs.py` generates clean SVG source files.
- `motion-check.sh` is a preliminary audit tool, not an accessibility certification.

Pending:
- Independent review of v0.2.1: Ergo's first-pass static review received (no critical/high findings; 2 medium, 4 low). Responses are in `audit/ergo-v0.2.1/REVIEW_1_RESPONSE.md`. The reviewer closed B1, B2 and B4 by static inspection and found no blocking defect (nothing executed by the reviewer; M2's 3:1 requirement stays blocking before forms; Windows/macOS unverified). The PR was then merged (see the decision log). Still open: M2 (3:1 control-border requirement, blocking before forms) and Windows/macOS verification of M1.
- Re-verify generated SVG files before use: `(cd design-system/v0.2.1/svg/clean-source && sha256sum -c SHA256SUMS)` from the repository root. Delivered SVG files may be re-signed with Content Credentials; the clean source is regenerated with `tools/make_svgs.py`.
- Original SVGs are kept separately in `design-system/v0.2.1/svg/concept/`.
- Test reduced-motion behavior in the actual implementation.
- Verify font files and licenses.
- Perform real accessibility and device testing when implementation exists.

### Shopify
Not started. Do not begin theme development until operational product validation justifies it.

### Product research
This is the next major business priority.

## 7. CURRENT PRIORITIES

1. (Done) v0.2.1 reviewed and merged into `main`. Next major priority: operational product and supplier validation.
2. Establish this shared project context and keep it updated.
3. Begin operational research of 15–20 product candidates.
4. Compare candidates using evidence and consistent criteria.
5. Narrow the selection to 3–5 products.
6. Validate supplier, fulfillment, quality and commercial feasibility.
7. Only then move toward store implementation and launch preparation.

## 8. DECISION LOG

Record significant decisions here.

| Date | Decision | Reason | Status |
|---|---|---|---|
| 2026-12-03 | GitHub becomes the shared project source of truth | Continuity between AI assistants | Active |
| 2026-12-03 | Keep v0.1 and v0.2 separate | Preserve project history | Required |
| 2026-12-03 | Product validation takes priority over Shopify development | Avoid building before validating the business | Active |
| 2026-12-03 | Design system v0.2.1 merged into `main` (PR #1, `49a502e`) | Project owner approved after independent static review; v0.1 and v0.2 preserved | Done |
| 2026-12-03 | Keep the preview's visual direction and refine Home, Collection, Product and Cart (`site-prototype/`) | Owner likes the direction; will review pages in detail before finalising; no Shopify implementation yet | Candidate, pending owner review |
| 2026-12-03 | Owner approved the static review of `site-prototype/` and moving to the detailed visual review, with conditions (see `site-prototype/OPEN_ITEMS.md`): P-M1 unverified until independently executed; P-M2 open (disclosure, not drawer); M2 blocks real forms; not an accessibility certification, final design approval or Shopify readiness | Keep track of everything still to validate | Active; PR #3 not merged |
| 2026-12-03 | Ergo resumed as independent technical reviewer | Earlier temporary unavailability ended; roles unchanged | Active |

Add new decisions rather than silently replacing previous ones.

## 9. TASK TRACKER

For each task, record:

- Task:
- Responsible AI/person:
- Status: Not started / In progress / Blocked / Completed
- Relevant files:
- Evidence of completion:
- Pending approvals:

Only mark tasks completed when their results have been verified.

## 10. SESSION HANDOFF PROTOCOL

At the end of every significant work session, the responsible AI should provide:

1. What was completed.
2. Files created or modified.
3. GitHub commits and exact paths, if applicable.
4. Decisions made and their rationale.
5. Problems discovered.
6. Work still pending.
7. Questions requiring user approval.
8. Recommended next task.

Update this document when project-level facts, decisions, priorities or responsibilities change.

Do not turn every temporary conversation detail into permanent project context. Keep this file focused on information needed to continue the project accurately.

---

**Core principle:** The user owns the project. Claude builds, Ergo independently audits, and ChatGPT coordinates strategy and research. GitHub preserves the shared context. No AI approval replaces the user's final decision.
