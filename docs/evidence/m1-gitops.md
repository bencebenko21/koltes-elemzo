# M1 bizonyíték: a main-re került változás magától megjelenik a dev környezetben

- Dátum: 2026-12-09
- Mérföldkő: M1 („Kész, ha”: a main-re került változás magától megjelenik a dev környezetben)
- Próbaváltozás: `3e33c15` (M1/c2). A `/health/live` válaszába bekerült a `commit` mező, amely az image-be égetett `GIT_SHA`-t mutatja.
- Környezet: helyi kind fürt (`kind-koltes`), Argo CD v3.6.4, `koltes-dev` Application. Az Argo CD-t kézzel **nem** frissítettük (nem volt `argocd app sync` vagy refresh-annotáció).

## Idővonal (UTC)
| Idő | Esemény |
|---|---|
| 18:05:21 | a felhasználó `3e33c15` pushára elindult a CI (run 48369551063) |
| 18:06:19 | a CI `deploy-dev` jobja pusholta a `9986ea6` „deploy(dev): sha-3e33c15” commitot |
| 18:07:00 | az Argo CD magától telepítette a `9986ea6` revíziót (history id 1) |

A CI indulásától a telepítésig 1 perc 39 mp; a bot commitjától 41 mp.

## 1. CI: `gh run watch 48369551063 --exit-status`
```
✓ test in 12s (ID 148537690911)
✓ image in 32s (ID 148537892490)
✓ deploy-dev in 7s (ID 148538334434)
exit=0
```

## 2. A bot commitja: `git pull --rebase && git log -3`
```
9986ea6  github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>  deploy(dev): sha-3e33c15
3e33c15  Bence Benkő <127554916+bencebenko21@users.noreply.github.com>  M1/c2: CI visszacommit a dev overlayba, commit mező a /health/live-ban
25c4991  Bence Benkő <127554916+bencebenko21@users.noreply.github.com>  M1/c1: kind, Argo CD, dev overlay, bootstrap
```
A bot commit tartalma (`git show 9986ea6`):
```
-    newTag: sha-def80b382bb1ac0af7ee5794ceccab7c37ccd32d
+    newTag: sha-3e33c1570fe12e381c5f560dd0849f149c4fbd9d
```

## 3. A bot commitja nem indított új futást (hurokvédelem): `gh run list` és `gh run list --commit 9986ea6…`
```
completed	success	M1/c2: CI visszacommit a dev overlayba, commit mező a /health/live-ban	ci	main	push	48369551063	1m3s	2026-12-09T18:05:21Z
completed	success	M1/c1: kind, Argo CD, dev overlay, bootstrap	ci	main	push	48367920654	54s	2026-12-09T17:57:18Z
completed	success	Merge pull request #1 from bencebenko21/m1b-ci-ellenorzes	ci	main	push	48366106917	1m2s	2026-12-09T17:48:22Z
completed	success	M1/b: CI-ellenőrzés eredménye	ci	m1b-ci-ellenorzes	pull_request	48365313856	15s	2026-12-09T17:44:28Z
futás a bot commitjára: 0 db
```

## 4. Argo CD: `kubectl -n argocd get application koltes-dev` és szinkron-történet
```
NAME         SYNC     HEALTH    REVISION
koltes-dev   Synced   Healthy   9986ea66faf0f69fff643eaaedad72720227f307
0  2026-12-09T18:00:33Z  25c499143ed939679f68a0b8d1b9b1463dbd049b
1  2026-12-09T18:07:00Z  9986ea66faf0f69fff643eaaedad72720227f307
```
A 0. bejegyzés a c1 kezdeti telepítése (bootstrap után), az 1. ez a próba.

## 5. A futó image: `kubectl -n dev get deploy api`
```
image: ghcr.io/bencebenko21/koltes-elemzo:sha-3e33c1570fe12e381c5f560dd0849f149c4fbd9d
```

## 6. Az app válasza: `kubectl -n dev port-forward svc/api 18000:80` és `curl localhost:18000/health/live`
```
{"status":"ok","commit":"3e33c1570fe12e381c5f560dd0849f149c4fbd9d"}
```
A `commit` mező megegyezik a próbaváltozás (`3e33c15`) teljes SHA-jával: `3e33c1570fe12e381c5f560dd0849f149c4fbd9d`.

## Eredmény
Az M1 „Kész, ha” feltétele teljesült: a main-re pusholt commit kézi beavatkozás nélkül, a CI visszacommitján és az Argo CD automatikus szinkronján keresztül megjelent a `dev` namespace-ben.
