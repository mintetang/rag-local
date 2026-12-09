import sys

from app.config import settings
from app.ingestion.pipeline import ingest_pdf
from app.rag.qa import RAGQA
from app.retrieval.vector_store import VectorStore

def ingest_all():
    pdf_files = list(settings.pdf_dir.glob("*.pdf"))

    if not pdf_files:
        print(f"No PDF files found in: {settings.pdf_dir}")
        return

    print(f"Found {len(pdf_files)} PDF(s).\n")

    for pdf in pdf_files:
        print(f"Ingesting: {pdf.name}")
        try:
            result = ingest_pdf(pdf)
            print(f"  Pages:  {result['pages_extracted']}")
            print(f"  Chunks: {result['chunks_created']}")
            print("  Status: Success\n")
        except Exception as exc:
            print(f"  ERROR: {exc}\n")

def interactive_ask():
    qa = RAGQA()
    store = VectorStore()
    documents = store.list_documents()

    print("=" * 60)
    print("LOCAL RAG QUESTION ANSWERING")
    print(f"LLM: {settings.llm_model}")
    print(f"Embedding: {settings.embedding_model}")
    print(f"Stored chunks: {store.count_chunks()}")
    print("=" * 60)

    print("\nAvailable documents:")
    print("  0. All documents (global search)")
    for index, document in enumerate(documents, start=1):
        print(f"  {index}. {document['source']} ({document['chunks']} chunks)")

    selection = input("\nSelect document number (Enter = all): ").strip()
    selected_source = None

    if selection:
        try:
            index = int(selection)
            if index < 1 or index > len(documents):
                print("Invalid selection. Using all documents.")
            else:
                selected_source = documents[index - 1]["source"]
        except ValueError:
            print("Invalid selection. Using all documents.")

    print(f"\nSearch scope: {selected_source or 'ALL DOCUMENTS'}")
    print("Enter 'exit' or 'quit' to stop.")
    print("=" * 60)

    while True:
        question = input("\nQuestion: ").strip()

        if question.lower() in {"exit", "quit"}:
            print("Goodbye.")
            break

        if not question:
            continue

        try:
            result = qa.ask(question, source=selected_source)

            print("\nAnswer:\n")
            print(result["answer"])

            if result["sources"]:
                print("\nSources:")
                for source in result["sources"]:
                    print(f"  - {source['source']} | Page {source['page']}")

            print(f"\nRetrieved chunks: {len(result['retrieved_chunks'])}")

        except Exception as exc:
            print(f"\nERROR: {exc}")

def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python main.py ingest")
        print("  python main.py ask")
        return

    command = sys.argv[1].lower()

    if command == "ingest":
        ingest_all()
    elif command == "ask":
        interactive_ask()
    else:
        print(f"Unknown command: {command}")

if __name__ == "__main__":
    main()
