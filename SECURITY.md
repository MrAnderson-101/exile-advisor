# Security policy

## Reporting a problem
If you find a security problem in Exile Advisor, please report it privately so it can be fixed before
it's public:

1. Go to the repo's **Security** tab → **Report a vulnerability**
   (https://github.com/MrAnderson-101/exile-advisor/security/advisories/new).
2. Describe what you found and how to reproduce it.

Please don't open a public issue for security problems. You'll get a reply as soon as possible, and
credit in the changelog if you'd like it.

## What counts
- Anything that would let Exile Advisor, or a file it reads, run code you didn't expect.
- Anything that sends data off your PC beyond what the README's "Everything it connects to" table lists.
- A download or release that doesn't match its published SHA-256 checksum.
- Any way to make the updater install something other than an official release.
- Anything that interacts with the game in a way the README says it doesn't.

## Supported versions
Only the latest release gets fixes. Please update before reporting.

## How releases are made
- Every release is built from this repo's code, tagged on GitHub, with the zip attached to the release.
- Each release's notes list the zip's SHA-256 checksum (see the README's "Check your download").
- The in-app **Update now** button only runs when you click it. It downloads only from this repo's GitHub
  Releases, refuses a zip whose checksum is missing or doesn't match the release notes, refuses a zip with
  paths outside the program folder, and keeps a copy of your previous version.
- Exile Advisor is distributed only through this repo's Releases page. A copy from anywhere else isn't
  an official release.
