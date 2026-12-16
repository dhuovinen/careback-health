# Deploy troubleshooting: "deployed, but the site shows old content"

Written after the 2026-12-16 incident. PRs #8 and #9 were merged and `tools/gcp/deploy.sh image app` reported
success, but carebackhealth.com kept serving the Dec 15 build. The cause was that `mhs-app`'s traffic was pinned to
a named revision (`mhs-app-00029-nap`, tag `preview`). New deploys never received traffic. Since PR #10, `deploy.sh`
runs `gcloud run services update-traffic --to-latest` after each service deploy.

Work through the steps below in order. Each step rules out one cause. Run them from the repo root on the machine
you deploy from. `PROJECT` is the staging project ID (OWNER_SETUP.md), and `REGION` is `us-east4`.

## Before you start: pasting into zsh

- Use the project **ID** (a name such as `mhs-staging-…`), not the project number (all digits). `gcloud projects
  list` shows both: the ID is the first column.
- Don't put a `$` in front of the value. `PROJECT_ID=$6850…` makes zsh read `$6850…` as an empty variable, and the
  script stops with "Set PROJECT_ID".
- Don't paste a line with a trailing `# comment`. zsh passes the comment words to the command (for example
  `gcloud auth login   # only if…` fails with "unrecognized arguments").
- If gcloud says your sign-in has expired, run `gcloud auth login` on its own line.

```
export PROJECT=<staging project id>
export REGION=us-east4
gcloud config set project "$PROJECT"
```

## 1. Is the checkout on the merged code?

The image is built from `git archive HEAD` and tagged with the short commit, so an old checkout deploys old code.

```
git remote -v
git checkout main && git pull
git log --oneline -3
git status
```

`origin` must be `github.com/dhuovinen/careback-health` (not the old my-health-spend repo), the merge you expect must
be at the top, and the tree should be clean (uncommitted changes are never in the image).

## 2. Was the image for that commit built?

```
gcloud artifacts docker images list $REGION-docker.pkg.dev/$PROJECT/mhs/mhs --include-tags --sort-by=~UPDATE_TIME --limit=3
```

A tag matching `git rev-parse --short=12 HEAD` should be at the top. If it's missing, the build failed: Docker Desktop
must be running, and `deploy.sh` prints the build error.

## 3. Does the image contain the change?

```
docker run --rm --platform=linux/amd64 --entrypoint grep $REGION-docker.pkg.dev/$PROJECT/mhs/mhs:<tag> -c "<new text>" /srv/mhs/src/mhs/web/templates/<page>.html
```

`0` means the tag holds an old build. `deploy.sh` never rebuilds a tag that already exists, so delete the tag and
deploy again:

```
gcloud artifacts docker images delete $REGION-docker.pkg.dev/$PROJECT/mhs/mhs:<tag> --quiet
PROJECT_ID=$PROJECT tools/gcp/deploy.sh image app
```

## 4. Is the serving revision running that image?

Compare the digest the revision runs with the digest of the tag:

```
gcloud run services describe mhs-app --region=$REGION --format="yaml(status.traffic)"
gcloud run revisions describe <revisionName from above> --region=$REGION --format="value(metadata.creationTimestamp,status.imageDigest)"
gcloud artifacts docker images describe $REGION-docker.pkg.dev/$PROJECT/mhs/mhs:<tag> --format="value(image_summary.digest)"
```

If the digests differ, or the traffic entry names a `revisionName` (rather than `latestRevision: true`), traffic is
pinned to an old revision. Send it to the newest:

```
gcloud run services update-traffic mhs-app --region=$REGION --to-latest
```

If the newest revision itself runs the wrong digest, deploy by digest:

```
gcloud run deploy mhs-app --region=$REGION --image=$REGION-docker.pkg.dev/$PROJECT/mhs/mhs@<sha256:…>
```

`gcloud run revisions list --service=mhs-app --region=$REGION --limit=5` shows whether new revisions were created
and which is ready.

## 5. Does the domain reach `mhs-app`?

```
dig +short carebackhealth.com
gcloud beta run domain-mappings list --region=$REGION
gcloud compute forwarding-rules list
```

The domain should resolve to Google's `216.239.3x.21` addresses and map to `mhs-app` in `REGION`. The domain-mappings
command needs `beta`. No forwarding rules means there's no load balancer in front.

## 6. Check the live page

```
curl -s https://carebackhealth.com/<page> | grep -o "<old text>\|<new text>"
```

The app sends `cache-control: no-store`, so a browser cache isn't the cause once this prints the new text.
