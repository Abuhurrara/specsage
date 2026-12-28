"""Parse untrusted files in a separate process that can be killed."""

import multiprocessing
import sys
from multiprocessing.connection import Connection

from app.rag.parsing import DocumentError, FileType, ParsedDocument, parse_document

_MEMORY_LIMIT_BYTES = 2 * 1024 * 1024 * 1024
_FAILURE = DocumentError("corrupt_file", "The file could not be read. It may be damaged.")


def _child(
    conn: Connection, data: bytes, file_type: FileType, max_pages: int, max_chars: int
) -> None:
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (_MEMORY_LIMIT_BYTES, _MEMORY_LIMIT_BYTES))
    result: ParsedDocument | DocumentError
    try:
        result = parse_document(data, file_type, max_pages=max_pages, max_chars=max_chars)
    except DocumentError as exc:
        result = exc
    except (Exception, MemoryError):
        result = _FAILURE
    conn.send(result)


def parse_isolated(
    data: bytes, file_type: FileType, *, max_pages: int, max_chars: int, timeout: float
) -> ParsedDocument:
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(
        target=_child, args=(sender, data, file_type, max_pages, max_chars), daemon=True
    )
    process.start()
    sender.close()
    try:
        if not receiver.poll(timeout):
            raise DocumentError("parse_timeout", "The document took too long to read.")
        try:
            result = receiver.recv()
        except EOFError:  # the child died, for example by running out of memory
            raise _FAILURE from None
    finally:
        process.kill()
        process.join()
        receiver.close()
    if isinstance(result, DocumentError):
        raise result
    return result
