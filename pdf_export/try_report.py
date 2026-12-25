"""Run the synthetic restart test and keep its PDF as ./march-sample.pdf."""

import hashlib
import os
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory

OUTPUT = "march-sample.pdf"
EXISTS = f"{OUTPUT} already exists. Move it before starting a new trial."


def trial():
    # Imported here so a missing dependency gets a short error.
    from pdf_export.test_restart import RestartTest

    with TemporaryDirectory() as folder:
        return RestartTest().restarted_pdf(folder)


def publish(pdf):
    """Link a complete 0600 file into place. Fails if the name exists, even as a symlink."""
    with NamedTemporaryFile(dir=".", prefix=f".{OUTPUT}-") as draft:
        draft.write(pdf)
        draft.flush()
        os.fsync(draft.fileno())
        os.link(draft.name, OUTPUT)


def main():
    """Return None on success, or a short error for stderr."""
    if len(sys.argv) != 1:
        return "This command takes no arguments."
    if os.path.lexists(OUTPUT):
        return EXISTS
    try:
        try:
            pdf = trial()
        except ImportError:
            return "A dependency is missing. Use the uv options from the PDF export README."
        except Exception:
            return "The restart trial failed. No PDF saved. Run pdf_export.test_restart for details."
        try:
            publish(pdf)
        except FileExistsError:
            return EXISTS
        except OSError:
            return f"Could not save {OUTPUT}. The folder must be writable and support hard links."
    except KeyboardInterrupt:
        return "Interrupted."
    print(f"Saved {OUTPUT}.")
    print("It takes at least 2 invoices to match 125 cents.")
    print("The second download after restart matched the first one.")
    print(f"SHA-256 {hashlib.sha256(pdf).hexdigest()}")


if __name__ == "__main__":
    sys.exit(main())
