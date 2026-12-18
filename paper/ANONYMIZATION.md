# Double-blind preparation

Whether the target conference uses double-blind review is not yet decided. Nothing below has been
applied to the default build; this is the checklist for a blind submission.

## In the manuscripts (switch provided)

Set `\anonymoustrue` near the top of `paper.tex` and `paper_extended.tex`. It replaces the author
block, hides the personal acknowledgment, replaces the repository URL and branch names in Artifact
Availability, and replaces the extended-report self-citation. The AI-assistance disclosure in the
acknowledgment stays, since IEEE requires it whether or not the paper is blind.

Still check by hand after switching:

- PDF metadata: `pdfinfo paper.pdf` (pdfTeX writes no author by default; keep it that way).
- `paper_extended.tex` appendices cite repository paths and commit hashes. Paths are not personal,
  but commit hashes resolve on the public repository; replace them with artifact-relative names if the
  venue treats that as identifying.
- Figures carry no names (matplotlib metadata is limited to the software name).

## In the artifact (not switchable; needs an anonymized export)

The public repository identifies the author in several places, so a blind artifact must be a
separate, scrubbed export (for example through an anonymizing repository mirror), not this repository:

- the GitHub owner name in every repository URL, and in `paper/*.md` and design notes;
- git history (author names and e-mail addresses in commits);
- local user names and home-directory paths recorded in raw trial specs and analysis outputs
  (Windows campaign specs under `X_READCOST/`, the CloudLab node paths in `X_CLOUDLAB*/`), and a
  laptop host name and Windows user path in `paper/REPRODUCIBILITY_APPENDIX.md`;
- the institution and the acknowledged person's name in `paper_extended.tex` and older notes.

Raw records are hash-bound: scrubbing them changes their hashes, so a blind export should either keep
them out and supply the analysis outputs only, or regenerate and publish a mapping from scrubbed to
original hashes after review.
