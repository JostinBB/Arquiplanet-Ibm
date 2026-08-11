from app.core.database import SessionLocal
from app.documents.dependencies import get_document_storage
from app.documents.lifecycle import reconcile_document_storage


def main() -> None:
    storage = get_document_storage()
    with SessionLocal() as session:
        result = reconcile_document_storage(session, storage)
    print(
        "Document storage reconciled: "
        f"restored={result.restored_objects}, purged={result.purged_objects}, "
        f"failed={result.failed_objects}"
    )


if __name__ == "__main__":
    main()
