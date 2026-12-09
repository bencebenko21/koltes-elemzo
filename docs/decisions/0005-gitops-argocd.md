# 0005: GitOps Argo CD-vel, image tag-frissítés CI-visszacommittal

- Dátum: 2026-12-09
- Állapot: elfogadva

## Kontextus
A SPEC szerint a kívánt állapot Gitben van, az Argo CD szinkronizál, és a main-re merge frissíti a dev overlayt. Valakinek be kell írnia az új image tag-et Gitbe.

## Döntés
- Környezetenként egy Argo CD Application (`deploy/argocd/app-dev.yaml`): forrás a publikus repó `main` ága, automatikus szinkron `prune` és `selfHeal` beállítással.
- A CI `deploy-dev` jobja az `image` után a `deploy/overlays/dev/kustomization.yaml` `newTag` sorát `sha-<teljes SHA>`-ra cseréli `sed`-del, ellenőrzi `grep`-pel, majd commitol és pushol a main-re a `github-actions[bot]` noreply identitásával.
- Írási jog (`contents: write`) csak ennek a jobnak van.
- Push előtt `git pull --rebase`, hogy egy közben érkezett commit ne buktassa el.
- Hurokvédelem (SPEC 9.7): a `GITHUB_TOKEN`-es push nem indít workflow-t; a `paths-ignore` kihagyja a csak overlay-t módosító pusht; a `concurrency` csoport sorba rendezi a futásokat.
- A `/health/live` a `commit` mezőben adja vissza az image-be égetett `GIT_SHA`-t, így kívülről is látszik, melyik commit fut.

## Indoklás
- `sed` és nem `kustomize edit`: nem kell újabb eszköz a CI-ba; a szigorú minta (`sha-` + 40 hexa) és a `grep` miatt a hibás csere elbuktatja a jobot.
- Argo CD Image Updater helyett CI-visszacommit: kevesebb komponens a fürtben, és minden telepítés egy látható, `git revert`-tel visszaállítható commit (SPEC rollback).

## Következmény
- Minden main pushra a CI is commitol, ezért helyben push előtt `git pull --rebase` kell (README).

## Alternatívák
- Argo CD Image Updater: még egy komponens és a GHCR figyelése; a telepítés nem jelenik meg önálló commitként.
- Mozgó tag (`latest`) + `imagePullPolicy: Always`: nem GitOps, nincs nyoma Gitben, és a rollback sem `git revert`.
