# Mail flow: from a supplier's mail to an answer

ADR-076. Built locally with a test mailbox; synthetic data only. Code: `modules/order_followup/src/order_followup/mail/`, `apps/backend/src/msa_backend/followup/{mailbox,mail_routes}.py`, website `components/followup/mail/`.

## 1. Steps

| Step | Who | Rule |
|---|---|---|
| Receive | program | one mail after the other from a folder of `.eml` files |
| Sender | program | the address book decides: known, new address of a known domain, unknown. Nothing is prepared for an unknown sender |
| Kind | rules now, an AI model later | order, specification, both, internal, other. A person can add "also about an order" |
| Order part | program | the existing reply comparison (`/replies`) |
| Specification part | SpecGuard, rules version | material and product are filled in only if one answer is possible; otherwise a person chooses |
| Items not found | person | may be a reading gap. Only a ticked item goes into the mail to the supplier |
| Drafts | program | supplier: what differs and what is missing, never our shortage. Internal: quality, copy to the buyer; material control if a stop date is known |
| Send | person | a button. The mail goes to the local outbox and never leaves the computer |
| Review and sign-off | person | the same as in SpecGuard; the program never signs off |

A text for colleagues cannot be addressed to a supplier, and a supplier's text only to that supplier. The backend checks this again when sending.

SpecGuard keeps its own entrance (`/specguard`) for documents that did not come by mail. Both use the same router (`msa_backend/routers/spec_cases.py`).

## 2. What is kept

Mails stay in the mailbox folder. The record of a mail holds results, not its text. Folder and records are git-ignored.

## 3. Later: online

Not built and not authorized. Sources read on 2027-01-01; check them again before building.

| Stage | How mail comes in | How mail goes out | What is needed |
|---|---|---|---|
| A. Public demo | each visitor gets an own simulated mailbox with synthetic mails | simulated outbox | expiry per visitor, daily limits |
| B. Trial with a company | the company forwards single mails to an address of ours | the user copies the text | accounts, data per user, deletion period, company consent before any AI |
| C. Connected mailbox | Microsoft Graph or Gmail | **a draft in the user's own mailbox; the user sends it there** | as B, plus the company's administrator |

Recommendation: A, then B, and C only for a company that asks for it. A draft in the user's own mailbox keeps the human step, the company's signature and its archive, and our service needs no right to send.

Facts behind this:
- Microsoft: `Mail.ReadWrite` reads and creates drafts without the right to send. Access can be limited to named mailboxes: [Graph](https://learn.microsoft.com/en-gb/graph/auth-limit-mailbox-access), [RBAC for Applications](https://learn.microsoft.com/Exchange/permissions-exo/application-rbac).
- Gmail: reading mail is a restricted scope. A public app needs verification, and a security assessment if data passes a server: [Google](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification). An app used only inside one organization is exempt: [FAQ](https://support.google.com/cloud/answer/13463817).
- Receiving by address: Cloudflare Email Routing takes up to 25 MiB per message: [limits](https://developers.cloudflare.com/email-routing/limits/).

Must exist before B: sign-in, strict separation by company, attachments opened in an isolated process with limits (exists: `spec_probe.read_safely`), virus check, a stated deletion period, no text in logs, checks that the sender is genuine (SPF, DKIM, DMARC results), and a stop switch. The address book comparison alone does not prove who wrote a mail.

`Mailbox` has four uses (list, read, contacts, outbox), so another source can replace the folder without changing the rest.

## 4. Limits

- The kind is found by rules that were written beside eight development mails. Their result is no score; the score comes from mails written and answered by someone else (`docs/planning/VIRTUAL_MAIL_BRIEF.md`).
- Scans are not read. A document of several products needs a person.
- Limits of the specifications are synthetic; the 3.2 mm glass has none on purpose, to show that case.
