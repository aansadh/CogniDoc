"""
Service layer for handling file-related operations in the Smart PDF QA API application.
"""

from repositories.file_repository import FileRepository
from models.db_models import FileModel
from exceptions import FileServiceError, ResourceNotFoundError
import logging

logger = logging.getLogger(__name__)

class FileServices:
    """
    Provides services for file metadata and RAG ingestion/deletion operations.
    """

    def __init__(self, ingestion, db):
        """
        Initializes the FileServices instance.

        Args:
            ingestion: The application RAG ingestion service.
            db: The database connection instance.
        """
        self.ingestion = ingestion
        self.db = db
        self.file_repository = FileRepository(self.db)

    async def process_file_upload(
        self,
        session_id: str,
        content: bytes,
        file_name: str,
    ):
        logger.debug(f"Processing file upload: session_id={session_id}, file_name={file_name}")
        file_id = None
        try:
            file_doc = FileModel(file_name=file_name, session_id=session_id)
            file_id = await self.file_repository.add_file_metadata(file_doc)

            logger.info(f"File metadata added successfully: file_id={file_id}")

            await self.ingestion.ingest(
                "pdf",
                content,
                document_id=file_id,
                file_id=file_id,
                session_id=session_id,
                source_name=file_name,
            )

            logger.info(f"File chunks indexed in PostgreSQL: file_id={file_id}")
            return file_id
        except Exception as e:
            logger.error(f"Error during file upload processing: {e}", exc_info=True)
            await self._rollback_add_file_metadata(session_id, file_id)
            raise FileServiceError(f"Failed to process file upload: {file_name}:  {e}")

    async def process_content_upload(
        self,
        session_id: str,
        content: str,
        file_name: str,
    ):
        logger.debug(f"Processing content upload: session_id={session_id}, file_name={file_name}")
        if not content.strip():
            logger.warning("Content is empty. Raising ValueError.")
            raise ValueError("Content cannot be empty.")

        file_id = None
        try:
            file_doc = FileModel(file_name=file_name, session_id=session_id)
            file_id = await self.file_repository.add_file_metadata(file_doc)

            logger.info(f"File metadata added successfully: file_id={file_id}")

            await self.ingestion.ingest(
                "text",
                content.strip(),
                document_id=file_id,
                file_id=file_id,
                session_id=session_id,
                source_name=file_name,
            )

            logger.info(f"Content chunks indexed in PostgreSQL: file_id={file_id}")
            return file_id
        except Exception as e:
            logger.error(f"Error during content upload processing: {e}", exc_info=True)
            await self._rollback_add_file_metadata(session_id, file_id)
            raise FileServiceError(
                f"Failed to process content upload: {file_name}: {e}"
            )

    async def process_web_upload(self, session_id: str, url: str):
        file_name = f"{url.strip()}-scr.txt"
        file_id = None
        try:
            file_id = await self.file_repository.add_file_metadata(
                FileModel(file_name=file_name, session_id=session_id)
            )
            await self.ingestion.ingest(
                "web",
                url.strip(),
                document_id=file_id,
                file_id=file_id,
                session_id=session_id,
                source_name=file_name,
            )
            return file_id, file_name
        except Exception as exc:
            await self._rollback_add_file_metadata(session_id, file_id)
            raise FileServiceError(f"Failed to process web source {url}: {exc}") from exc

    async def process_file_deletion(
        self, session_id: str, file_id: str = None
    ):
        logger.debug(f"Processing file deletion: session_id={session_id}, file_id={file_id}")
        try:
            await self.ingestion.delete_document(session_id=session_id, file_id=file_id)
            logger.info(f"RAG chunks deleted: file_id={file_id}")

            await self.file_repository.delete_file_metadata(session_id, file_id)
            logger.info(f"File metadata deleted: file_id={file_id}")
        except ResourceNotFoundError as e:
            logger.warning(f"Resource not found during file deletion: {e}")
            raise
        except Exception as e:
            logger.error(f"Error during file deletion processing: {e}", exc_info=True)
            raise FileServiceError(
                f"Failed to delete file: {file_id} for session {session_id}: {e}"
            )

    async def _rollback_add_file_metadata(self, session_id: str, file_id: str):
        logger.debug(f"Rolling back file metadata addition: session_id={session_id}, file_id={file_id}")
        if file_id:
            try:
                await self.file_repository.delete_file_metadata(session_id, file_id)
                logger.info(f"Rollback successful: file_id={file_id}")
            except Exception as e:
                logger.error(
                    f"Failed to roll back file metadata for session {session_id} and file {file_id}: {e}",
                    exc_info=True,
                )
