import { Pencil, Trash2, X } from "lucide-react";

export default function CategoryManagerModal({ open, onClose, categoryBusy, editingCategoryId, categoryName, onCategoryNameChange, categoryDescription, onCategoryDescriptionChange, onCancelEdit, onSave, categoryError, categories, onBeginEdit, onRemove }) {
  if (!open) return null;
  return <div className="overlay categoryManagerOverlay" onClick={() => !categoryBusy && onClose()}>
    <div className="modal categoryManagerModal" role="dialog" aria-modal="true" aria-labelledby="categoryManagerTitle" onClick={(event) => event.stopPropagation()}>
      <div className="modalhead">
        <div><h2 id="categoryManagerTitle">Manage document categories</h2><p>Each document has exactly one category. Categories in use cannot be deleted.</p></div>
        <button type="button" onClick={onClose} disabled={categoryBusy} aria-label="Close category manager"><X /></button>
      </div>
      <form onSubmit={onSave} className="categoryForm">
        <label>{editingCategoryId == null ? "New category name" : "Rename category"}<input value={categoryName} onChange={(event) => onCategoryNameChange(event.target.value)} maxLength={100} required placeholder="e.g. Research" /></label>
        <label>Description (optional)<input value={categoryDescription} onChange={(event) => onCategoryDescriptionChange(event.target.value)} maxLength={500} placeholder="Brief description" /></label>
        <div className="modalfoot">
          {editingCategoryId != null && <button className="secondary" type="button" onClick={onCancelEdit}>Cancel edit</button>}
          <button className="primary" type="submit" disabled={categoryBusy || !categoryName.trim()}>{categoryBusy ? "Saving…" : editingCategoryId == null ? "Add category" : "Save changes"}</button>
        </div>
      </form>
      {categoryError && <p className="categoryManagerError" role="alert">{categoryError}</p>}
      <div className="categoryManagerList">{categories.map((category) => <div className="categoryManagerItem" key={category.id}>
        <div><b>{category.name}</b><small>{category.description || "No description"} · {category.document_count ?? 0} document(s)</small></div>
        <div><button type="button" className="iconButton" title={`Edit ${category.name}`} onClick={() => onBeginEdit(category)}><Pencil size={15} /></button><button type="button" className="iconButton" title={`Delete ${category.name}`} disabled={categoryBusy || Number(category.document_count) > 0} onClick={() => onRemove(category)}><Trash2 size={15} /></button></div>
      </div>)}</div>
    </div>
  </div>;
}
