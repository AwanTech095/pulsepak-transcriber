# Initial development setup

Tools verified on the development machine:

| Tool | Installed version |
| --- | --- |
| Python | 3.12.5 |
| Node.js | 22.14.0 |
| npm | 10.9.2 |
| Git | 2.53.0.windows.2 |

These are observed versions, not application compatibility requirements. Check package requirements when each component is introduced.

The project has its own local Git repository because the parent Desktop directory is already part of another repository. Run this project's Git commands from `pulsepak-transcriber/`.

## GitHub connection

Suggested repository name: `pulsepak-transcriber`.

Create an empty private GitHub repository. Leave the README, gitignore, and license initialization options unchecked because the local project already exists. Connect the existing local repository to GitHub rather than cloning a second copy.

## Next component

Build a small Python transcription experiment with one sample audio file. Provider credentials and dependencies will be configured in that step.
