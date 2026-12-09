# Local RAG frontend — minimal responsive update

## Files changed
- `src/App.jsx`
- `src/App.css`
- `src/index.css`

`src/api.js`, `package.json`, backend endpoints, database schema, and retrieval behavior are unchanged.

## Main UI changes
- Responsive mobile navigation drawer with backdrop.
- Responsive chat header, conversation layout, composer, and source citations.
- Responsive document cards replacing the fixed three-column document layout.
- Keyboard-accessible drag-and-drop upload area.
- Multiple file selection and sequential uploads.
- Per-file queued / uploading / indexed / failed status.
- Clear upload errors and successful indexing feedback.
- Minimal neutral styling with fewer gradients, shadows, and decorative elements.
- Reduced-motion preference support.

## Supported upload formats
PDF, DOCX, TXT, Markdown (`.md`).

## Apply to the existing project
1. Back up the current `C:\Projects\rag-local\frontend\src` folder.
2. Copy the `src` folder from this update over the existing frontend `src` folder.
3. Keep the existing `package.json`, lockfile (if present), `src/api.js`, and Vite configuration.
4. From `C:\Projects\rag-local\frontend`, run `npm run build`.
5. Start the frontend and verify desktop, tablet, and mobile widths.

## Important
- This is a frontend-only change.
- No backend or database changes are included.
- Original source files are retained in `backup_before_minimal_responsive_20261204_065255/`.
- A production build could not be run in this environment because npm dependencies were not installed and dependency installation timed out. JSX syntax was checked successfully; run the project's build locally before replacing the working frontend.
