import { LoaderCircle, CheckCircle2 } from "lucide-react";

export default function CreateTextDocumentPage({
  createdDocumentTitle,
  onTitleChange,
  createdDocumentText,
  onTextChange,
  createdDocumentCategory,
  onCategoryChange,
  categoriesLoading,
  categoryLoadError,
  categories,
  onRetryCategories,
  createdDocumentError,
  createdDocumentSaving,
  createdDocumentProgress,
  createdDocumentSuccess,
  onOpenDocument,
  onClear,
  onSave,
  uploading,
  onBackHome,
}) {
  return (
    <section className="docpage createTextPage">
      <div className="heading createTextHeading">
        <div><h1>Create Text Document</h1><p>Write or paste content, choose a category, and add it to your indexed documents.</p></div>
        <button type="button" className="secondary" onClick={onBackHome}>Back to Home</button>
      </div>
      <div className="createTextForm">
        <label className="createTextField">
          <span>Document title</span>
          <input type="text" value={createdDocumentTitle} onChange={onTitleChange} placeholder="e.g. Meeting Notes" disabled={createdDocumentSaving} />
          <small>The document will be saved with a .txt extension.</small>
        </label>
        <label className="createTextField">
          <span>Document content</span>
          <textarea value={createdDocumentText} onChange={onTextChange} placeholder="Type or paste your text here…" disabled={createdDocumentSaving} />
        </label>
        <label className="createTextField">
          <span>Category</span>
          <select value={createdDocumentCategory} onChange={onCategoryChange} disabled={categoriesLoading || Boolean(categoryLoadError) || createdDocumentSaving}>
            {categoriesLoading ? <option value="">Loading categories…</option> : categories.length === 0 ? <option value="">No categories available</option> : categories.map((category) => <option key={category.id} value={String(category.id)}>{category.name}</option>)}
          </select>
          {categoryLoadError ? <small className="createTextError">{categoryLoadError} <button type="button" className="textButton" onClick={onRetryCategories}>Retry</button></small> : categoriesLoading ? <small>Loading your document categories…</small> : <small>General is selected by default when available.</small>}
        </label>
        {createdDocumentError && <p className="createTextError" role="alert">{createdDocumentError}</p>}
        {createdDocumentSaving && <p className="createTextProgress" role="status"><LoaderCircle className="spin" size={16} /> {createdDocumentProgress || "Saving and indexing document…"}</p>}
        {createdDocumentSuccess && <div className="createTextSuccess" role="status"><CheckCircle2 size={17} /><span>{createdDocumentSuccess.message}</span><button type="button" className="textButton" onClick={() => onOpenDocument(createdDocumentSuccess.source)}>Open document</button></div>}
        <div className="createTextActions">
          <button type="button" className="secondary" disabled={createdDocumentSaving || (!createdDocumentTitle && !createdDocumentText && !createdDocumentError && !createdDocumentSuccess)} onClick={onClear}>Clear</button>
          <button type="button" className="primary" onClick={onSave} disabled={createdDocumentSaving || uploading || categoriesLoading || Boolean(categoryLoadError)}>
            {createdDocumentSaving ? <><LoaderCircle className="spin" size={15} /> Saving &amp; indexing…</> : "Save & Index Document"}
          </button>
        </div>
      </div>
    </section>
  );
}
