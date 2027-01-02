# When something goes wrong

## The website is broken or shows something wrong
Every publish is a numbered version (`frontend/package.json`), tested first and opened afterwards. If the new one is not healthy, the one before is put back by itself.

To go back by hand, any one of these:
- **Phone or computer:** GitHub → Actions → *Publish or go back* → Run workflow → *go back one version*
- **Mac:** `scripts/release/go_back.sh`
- **Cloudflare:** Workers → vmd-bullion → Deployments → ⋯ → Rollback

It takes under a minute. Doing it twice goes two versions back, and a version that failed its check is skipped. Rates, news and the database are not touched. Cloudflare keeps the last 100 versions.

## The database is damaged or something was deleted
Stop the damage first: GitHub → Actions → disable *KJPL Rate Collector*, and turn off the timer in Cloudflare (`vmd-rate-timer`). The site goes on showing its last copy.

1. **Noticed within 6 hours:** Neon → Backup & restore → pick a minute just before it happened. This is the quickest, and loses the least.
2. **Later than that:** use a nightly backup.
   1. GitHub → Actions → *Database backup* → pick a night → download `vmd-database`.
   2. In Neon make a new branch, and copy its address for the role `neondb_owner`.
   3. `TARGET_DATABASE_URL='...' scripts/release/restore_database.sh vmd-database-....dump.gpg`
   4. Run `deploy/neon/roles_and_grants.sql` on that branch, so that the collectors may write again.
   5. Look at the rates. If they are right, make it the default branch and put its addresses in the GitHub secrets and in Cloudflare.
3. **Last resort:** the snapshot `before-v1.0.0-2026-12-30` in Neon.

Turn the collector and the timer on again.

## Backups
Every night at about 1 am: the database is copied, the copy is restored into a test database to prove that it works, and it is locked with `BACKUP_PASSWORD`. GitHub keeps each for 60 days. Because this repository is public, anyone can download the locked file, so the password must be long. **Without the password no backup can be opened**, so keep it in a password manager as well.

## Secrets this needs (GitHub → Settings → Secrets and variables → Actions)
| Name | What it is |
|---|---|
| `BACKUP_PASSWORD` | A long password you make up. Not used anywhere else |
| `CLOUDFLARE_API_TOKEN` | From Cloudflare → My Profile → API Tokens → *Edit Cloudflare Workers*, only for this account. Only needed to publish or go back from GitHub |

## A new version number
Small fix 1.0.0 → 1.0.1, something new → 1.1.0: `cd frontend && npm version patch` or `minor`, `--no-git-tag-version`.
