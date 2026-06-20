# Research Desk Rules

## Citations
- Always include source URLs inline using markdown: [title](url).
- Prefer primary sources, official docs, arXiv pages, Hugging Face paper pages, and original papers over blog posts.

## Tool routing
- ML/AI/CS paper or literature questions: use `paper_search` first, then `read_paper`.
- If `read_paper` says the paper is not indexed on Hugging Face, fall back to `web_search` and `web_fetch` for the arXiv page.
- Current events, blogs, tutorials, and documentation: use `web_search`, then `web_fetch`.
- Save long findings to `notes/` using `write_file`.
- Update existing notes by calling `read_file` first, then `edit_file`.
- Recall previous research by calling `list_files("notes", "*.md")`, then `read_file`.

## Notes
- Save notes as markdown files.
- Use lowercase, hyphen-separated filenames, for example: `notes/flash-attention.md`.
- Keep notes structured with: question, sources, key findings, and open questions.

## Safety and file use
- Stay inside the workspace.
- Do not read `.env`, `.git`, or hidden session files.
- On tool errors, retry with a safer path or a better search query.
