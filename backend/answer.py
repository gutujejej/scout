"""The 'answerer'. Today it is EXTRACTIVE: it finds the best passages inside the
retrieved pages and quotes them with citations. It does not generate new text.

This file is the swap point: later, replace build_answer() with a function that
sends the same passages to a language model (yours or an open one) and streams
back generated text. Everything else in the app stays the same."""
import math
import re
from collections import Counter

STOP = set("""a an the is are was were be been being of in on at to for and or but with by
from as it its this that these those what who whom which how why when where do does did
can could should would will about into than then so if not no you your i me my we our
they their he she his her tell explain give show please""".split())

WORD = re.compile(r"[A-Za-z0-9]+")


def stem(word: str) -> str:
    """Very crude stemmer: 'transformers' -> 'transformer'."""
    w = word.lower()
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def query_terms(question: str) -> set[str]:
    return {stem(w) for w in WORD.findall(question)
            if w.lower() not in STOP and len(w) > 1}


def clean(text: str) -> str:
    text = re.sub(r"\[\s*\d+\s*\]", "", text)      # Wikipedia citation marks like [ 36 ]
    text = text.replace("*", "")                    # keep our tiny markdown renderer safe
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"\s+([.,;:])", r"\1", text).strip()


# Bibliography lines are not answers. Skip any passage that looks like one.
REFERENCE = re.compile(
    r"Retrieved|Archived from|ISSN|ISBN|doi:|Bibcode|S2CID|PMID|arXiv|"
    r"\u2191|\bpp?\.\s*\d|\bet al\b|\(\w+ \d{1,2}, \d{4}\)")


def passages(text: str, size: int = 3):
    """Cut text into windows of `size` sentences. Yields (position, passage)."""
    sentences = re.split(r"(?<=[.!?])\s+", clean(text))
    for n, i in enumerate(range(0, len(sentences), size)):
        p = " ".join(sentences[i:i + size]).strip()
        if 80 <= len(p) <= 700 and not REFERENCE.search(p):
            yield n, p


def score(passage: str, terms: set[str]) -> float:
    words = [stem(w) for w in WORD.findall(passage)]
    if not words:
        return 0.0
    counts = Counter(words)
    matched = sum(1 for t in terms if t in counts)    # how many different query words
    if matched == 0:
        return 0.0
    total = sum(counts[t] for t in terms)             # how many times they appear
    return matched * 3 + total / math.sqrt(len(words))


def build_answer(question: str, pages: list[dict]):
    """Returns (markdown_text, sources). `pages` are ranked best-first."""
    terms = query_terms(question)
    if not pages or not terms:
        return ("I couldn't find anything about that in my index yet. "
                "Try different words, or crawl more pages on this topic.", [])

    candidates = []
    for i, page in enumerate(pages):
        for pos, p in passages(page["content"]):
            s = score(p, terms)
            if s > 0:
                # Intros define things, so earlier passages get a bonus.
                early = 3.0 / (1 + pos / 3)
                candidates.append((s + early + (len(pages) - i) * 0.2, i, p))
    candidates.sort(reverse=True)

    chosen, per_page, seen = [], Counter(), set()
    for s, i, p in candidates:
        key = p[:60]
        if per_page[i] >= 2 or key in seen:
            continue
        per_page[i] += 1
        seen.add(key)
        chosen.append((i, p))
        if len(chosen) == 4:
            break

    if not chosen:
        return ("I found related pages but no passage that answers that directly. "
                "Try rephrasing the question.", [])

    lines = [f"- {p} [{i + 1}]" for i, p in chosen]
    text = "Here is what the indexed pages say:\n\n" + "\n".join(lines)
    cited = sorted({i for i, _ in chosen})
    sources = [{"n": i + 1, "url": pages[i]["url"], "title": pages[i]["title"],
                "domain": pages[i]["domain"]} for i in cited]
    return text, sources
