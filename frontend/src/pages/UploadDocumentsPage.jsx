  import DropZone from "../components/upload/DropZone";
import UploadQueue from "../components/upload/UploadQueue";

export default function UploadDocumentsPage({ categories, selectedUploadCategory, onCategoryChange, uploading, dragActive, onChooseFile, onDragEnter, onDragOver, onDragLeave, onDrop, uploadItems, onClearActivity, onOpenDocument }) {
  return <section className="docpage">
    <div className="heading"><div><h1>Upload documents</h1><p>Add files to index them in your local knowledge base.</p></div></div>
    <div className="uploadSection">
      <label className="uploadCategorySelect">
        <span>Category for new uploads</span>
        <select value={selectedUploadCategory} onChange={(event) => onCategoryChange(event.target.value)} disabled={uploading}>
          {categories.map((category) => <option key={category.id} value={String(category.id)}>{category.name}</option>)}
        </select>
        <small>New documents are assigned to this category after indexing. Existing categories are preserved when documents are re-indexed.</small>
      </label>
      <DropZone dragActive={dragActive} uploading={uploading} onChooseFile={onChooseFile} onDragEnter={onDragEnter} onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop} />
      <UploadQueue items={uploadItems} uploading={uploading} onClear={onClearActivity} onOpenDocument={onOpenDocument} />
    </div>
  </section>;
}
