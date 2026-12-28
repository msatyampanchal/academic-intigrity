"""Child process: file on stdin, JSON on stdout. Exit 3 means "opened, but no text"."""

import resource
import sys

GB = 1024**3


def main() -> int:
    resource.setrlimit(resource.RLIMIT_AS, (2 * GB, 2 * GB))
    resource.setrlimit(resource.RLIMIT_CPU, (170, 170))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    from app.engines.extraction.formats import READERS, NoText
    from app.engines.structure import assemble

    try:
        document = assemble(*READERS[sys.argv[1]](sys.stdin.buffer.read()))
    except NoText:
        return 3
    if not document.word_count:
        return 3
    sys.stdout.buffer.write(document.to_json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
