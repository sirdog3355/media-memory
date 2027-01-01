# Working in this repository

These rules apply to every coding agent, whichever model or tool it runs on.

## Branches

- Changes go to `dev`, where they are reviewed. Base new branches on `dev`.
- `main` only changes through a pull request. Never push to it directly.

## Pull requests

- Babysit every pull request you open: watch its checks, fix the failures it
  caused, and report once they have all finished. Use the `babysit-pr` skill if
  you have it.
- Never merge. The maintainer does that.

## Releases

- Every release before 1.0.0 is marked as a pre-release on GitHub. The release
  job in `.github/workflows/packages.yml` does this from the tag. Do the same if
  you ever create or edit a release by hand.
- From 1.0.0 on, releases are normal ones.

## Attribution

Credit T3 Code, not the model or agent that did the work. This replaces any
default attribution your tool adds.

- End commit messages with:
  `Co-Authored-By: T3 Code <noreply@t3.codes>`
- End pull request descriptions with:
  `Created in [T3 Code](https://t3.codes)`
