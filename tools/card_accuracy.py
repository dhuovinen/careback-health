"""Measure how well the card reader reads the held-out card corpus (ING-11, TC-ING-11-13).

    uv run tools/make_card_corpus.py      # once, or after changing the generator
    uv run tools/card_accuracy.py         # per-field accuracy; --misses lists each wrong field

Rules only, on the cards' text (the OCR step is measured separately where Tesseract is installed). Synthetic cards
only; never point it at real cards.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mhs.ingest.card_accuracy import evaluate  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("corpus", type=Path, nargs="?", default=ROOT / "tests" / "card-corpus")
    parser.add_argument("--misses", action="store_true", help="list every field read wrong")
    args = parser.parse_args()
    result = evaluate(args.corpus)
    print(f"{result.cards} cards, overall {result.overall:.1%} of printed fields read right\n")
    print(f"{'field':<24}{'right':>7}{'of':>5}{'rate':>9}")
    for name, s in result.fields.items():
        print(f"{name:<24}{s.right:>7}{s.total:>5}{s.rate:>9.1%}")
        if args.misses:
            for m in s.misses:
                print(f"    {m}")


if __name__ == "__main__":
    main()
