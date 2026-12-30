"""Files documents in a case folder with a plain ASCII copy beside each one.

Reads one JSON request on stdin, prints one JSON answer. Nothing leaves this Mac.
  {"op": "root",  "cwd": ...}
  {"op": "stash", "data": ..., "items": [{"text"} | {"path"} | {"base64", "name"}]}
  {"op": "save",  "data": ..., "cwd": ..., "source", "folder", "title", "date", "from", "about"}
A case folder is one holding paper-trail.json: {"folders": ["work", ...]}.
Originals are copied, never moved or changed, and no file is ever overwritten.
"""
import base64, datetime, email, email.policy, hashlib, html, json, os, re, shutil
import subprocess, sys, tempfile, time, unicodedata
from pathlib import Path

MARKER, INDEX, LEDGER = "paper-trail.json", "DOCUMENTS.md", "paper-trail-ledger.jsonl"
HERE = Path(__file__).resolve().parent
PLAIN = {".txt", ".md", ".csv", ".text", ".log"}
OFFICE = {".doc", ".docx", ".rtf", ".odt", ".html", ".htm", ".webarchive"}
IMAGE = {".png", ".jpg", ".jpeg", ".heic", ".tif", ".tiff", ".gif", ".webp"}
KINDS = PLAIN | OFFICE | IMAGE | {".pdf", ".eml"}
KEEP_ITEMS, KEEP_DAYS = 30, 7


class Problem(Exception):
    pass


CHARS = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2033": '"',
    "\u00ab": '"', "\u00bb": '"', "\u2039": "'", "\u203a": "'",
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "--",
    "\u2015": "--", "\u2212": "-", "\u00ad": "", "\u2026": "...",
    "\u2022": "*", "\u00b7": "*", "\u25cf": "*", "\u25cb": "o", "\u25e6": "o",
    "\u25aa": "*", "\u25ab": "*", "\u25a0": "*", "\uf0b7": "*", "\u2043": "-",
    "\u2610": "[ ]", "\u25a1": "[ ]", "\u2611": "[x]", "\u2612": "[x]",
    "\u2713": "[check]", "\u2714": "[check]", "\u2717": "[x]", "\u2718": "[x]",
    "\u2190": "<-", "\u2192": "->", "\u21d2": "=>", "\u2194": "<->",
    "\u2264": "<=", "\u2265": ">=", "\u2260": "!=", "\u2248": "~", "\u00b1": "+/-",
    "\u00d7": "x", "\u00f7": "/", "\u00b0": " deg", "\u00b5": "u", "\u03bc": "u",
    "\u00a9": "(c)", "\u00ae": "(R)", "\u2122": "(TM)", "\u00a7": "Sec. ",
    "\u20ac": "EUR ", "\u00a3": "GBP ", "\u00a2": " cents", "\u00df": "ss",
    "\u00e6": "ae", "\u00c6": "AE", "\u0153": "oe", "\u0152": "OE",
    "\u00f8": "o", "\u00d8": "O", "\u2044": "/", "\u2028": "\n", "\u2029": "\n",
    "\u0085": "\n",
}


def to_ascii(text):
    """ASCII text, and the characters that had no plain equal (kept as [name])."""
    out, named = [], []
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for ch in text:
        if ch in "\n\t\f" or " " <= ch <= "~":
            out.append(ch)
        elif ch in CHARS:
            out.append(CHARS[ch])
        elif unicodedata.category(ch) == "Zs":
            out.append(" ")
        elif unicodedata.category(ch) in ("Cf", "Cc", "Mn", "Me"):
            continue
        else:
            flat = "".join(CHARS.get(c, c) for c in unicodedata.normalize("NFKD", ch))
            flat = "".join(c for c in flat if not unicodedata.combining(c))
            if flat and flat.isascii():
                out.append(flat)
            else:
                name = unicodedata.name(ch, f"U+{ord(ch):04X}").lower()
                named.append(name)
                out.append(f"[{name}]")
    lines = [line.rstrip() for line in "".join(out).replace("\f", "\n\n").split("\n")]
    result = re.sub(r"\n{4,}", "\n\n\n", "\n".join(lines)).strip("\n") + "\n"
    assert result.isascii()
    return result, named


def run(argv, timeout=120):
    try:
        done = subprocess.run(argv, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise Problem(f"{argv[0]} is not installed")
    except subprocess.TimeoutExpired:
        raise Problem(f"{Path(argv[0]).name} took too long")
    if done.returncode:
        raise Problem(f"{Path(argv[0]).name}: {done.stderr.decode(errors='replace').strip()[:300]}")
    return done.stdout.decode("utf-8", errors="replace")


def ocr(paths):
    tool = HERE / "ocr"
    if not tool.exists():
        run(["swiftc", "-O", str(HERE / "ocr.swift"), "-o", str(tool)], timeout=240)
    return run([str(tool), *map(str, paths)], timeout=240).split("\f")[: len(paths)]


def tool_path(name):
    return shutil.which(name) or f"/opt/homebrew/bin/{name}"


def pdf_text(path):
    pages = run([tool_path("pdftotext"), "-layout", "-enc", "UTF-8", str(path), "-"]).split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    count = re.search(r"^Pages:\s+(\d+)", run([tool_path("pdfinfo"), str(path)]), re.M)
    count = int(count.group(1)) if count else len(pages)
    pages += [""] * (count - len(pages))
    scanned = [i for i, page in enumerate(pages) if len(re.sub(r"\s", "", page)) < 25]
    if scanned:
        with tempfile.TemporaryDirectory() as tmp:
            images = []
            for i in scanned:
                base = Path(tmp) / f"p{i}"
                run([tool_path("pdftoppm"), "-r", "200", "-png", "-singlefile", "-f", str(i + 1), "-l", str(i + 1), str(path), str(base)])
                images.append(base.with_suffix(".png"))
            for i, text in zip(scanned, ocr(images)):
                if len(text.strip()) > len(pages[i].strip()):
                    pages[i] = text
    how = "read from the PDF"
    if scanned:
        how = f"{len(scanned)} of {count} pages read by text recognition"
    return "\n\n".join(f"--- page {i + 1} of {count} ---\n{p.strip(chr(10))}" for i, p in enumerate(pages)), how


def eml_text(path):
    message = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
    head = [f"{key}: {message[key]}" for key in ("From", "To", "Cc", "Date", "Subject") if message[key]]
    body = message.get_body(preferencelist=("plain", "html"))
    text = body.get_content() if body else ""
    if body and body.get_content_type() == "text/html":
        text = re.sub(r"(?is)<(script|style).*?</\1>", "", text)
        text = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", text)
        text = html.unescape(re.sub(r"<[^>]+>", "", text))
    files = [part.get_filename() or "unnamed" for part in message.iter_attachments()]
    if files:
        text += "\n\nAttachments (not extracted): " + ", ".join(files)
    return "\n".join(head) + "\n\n" + text, "read from the email"


def plain_text(path):
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding), "as written"
        except UnicodeDecodeError:
            continue


def extract(path):
    kind = path.suffix.lower()
    if kind == ".pdf":
        return pdf_text(path)
    if kind == ".eml":
        return eml_text(path)
    if kind in PLAIN:
        return plain_text(path)
    if kind in OFFICE:
        argv = ["/usr/bin/textutil", "-convert", "txt", "-encoding", "UTF-8", "-stdout"]
        if kind in {".html", ".htm"}:
            try:
                path.read_bytes().decode("utf-8")
                argv += ["-inputencoding", "UTF-8"]
            except UnicodeDecodeError:
                pass
        return run([*argv, str(path)]), "read from the document"
    if kind in IMAGE:
        return ocr([path])[0], "read by text recognition"
    raise Problem(f"cannot read {kind or 'this kind of'} files; try PDF, image, email, Word or text")


def find_root(cwd):
    for folder in [Path(cwd), *Path(cwd).parents]:
        if (folder / MARKER).is_file():
            return folder
    return None


def stash(request):
    box = Path(request["data"]) / "stash"
    box.mkdir(parents=True, exist_ok=True)
    os.chmod(box, 0o700)
    found = []
    for item in request["items"]:
        if "path" in item:
            path = Path(os.path.expanduser(item["path"]))
            if path.is_file() and path.suffix.lower() in KINDS:
                found.append({"source": str(path), "what": "file", "name": path.name})
            continue
        if "base64" in item:
            raw = b"".join(base64.b64decode(piece) for piece in item["base64"])
            suffix = Path(item["name"]).suffix.lower()
        else:
            raw, suffix = item["text"].encode("utf-8"), ".txt"
        if suffix not in KINDS or not raw.strip():
            continue
        name = f"item-{hashlib.sha256(raw).hexdigest()[:10]}"
        spot = box / (name + suffix)
        spot.write_bytes(raw)
        os.chmod(spot, 0o600)
        found.append({"source": name, "what": "text" if "text" in item else "attachment", "name": item.get("name", f"{len(item.get('text', ''))} characters")})
    # Only this mod's own temporary copies are cleared here.
    now = time.time()
    held = sorted(box.glob("item-*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for i, spot in enumerate(held):
        if i >= KEEP_ITEMS or now - spot.stat().st_mtime > KEEP_DAYS * 86400:
            spot.unlink()
    return {"found": found}


def ledger(root):
    path = root / LEDGER
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def cell(text):
    return re.sub(r"\s+", " ", str(text)).replace("|", "\\|").strip()


def write_index(root, rows):
    lines = ["# Documents", "", "Written by paper-trail each time a document is saved. Newest first. Do not edit by hand.", "",
             "| date | from | about | original | ASCII copy |", "|---|---|---|---|---|"]
    for row in sorted(rows, key=lambda r: (r["date"] or "0", r["saved"]), reverse=True):
        lines.append("| " + " | ".join(cell(x) for x in (row["date"] or "not known", row["from"] or "not known", row["about"], row["file"], row["ascii"])) + " |")
    fresh = root / (INDEX + ".new")
    fresh.write_text("\n".join(lines) + "\n")
    os.replace(fresh, root / INDEX)


def save(request):
    root = find_root(request["cwd"])
    if not root:
        raise Problem("this session is not in a case folder")
    folders = json.loads((root / MARKER).read_text())["folders"]
    if request["folder"] not in folders:
        raise Problem(f"folder must be one of: {', '.join(folders)}")
    date = request.get("date") or ""
    if date:
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            raise Problem("date must look like 2026-02-20, or be left out if not known")
    title = to_ascii(request["title"])[0]
    title = re.sub(r"\s+", " ", re.sub(r'[/\\:*?"<>|\[\]]+', " ", title)).strip(" .")[:110].strip()
    if not title:
        raise Problem("give the document a title")
    if date and date not in title:
        title = f"{title} {date}"

    source = request["source"]
    if re.fullmatch(r"item-[0-9a-f]{10}", source):
        hits = list((Path(request["data"]) / "stash").glob(source + ".*"))
        if not hits:
            raise Problem("that item is no longer held; paste or drop it again")
        path = hits[0]
    else:
        path = Path(os.path.expanduser(source))
        if not path.is_absolute() or not path.is_file():
            raise Problem(f"no file at {source}")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    rows = ledger(root)
    for row in rows:
        if row["sha256"] == digest and (root / row["file"]).exists():
            return {"status": "already saved", "file": row["file"], "ascii": row["ascii"]}

    text, how = extract(path)
    plain, named = to_ascii(text)
    here = path.resolve().is_relative_to(root.resolve())
    folder = root / request["folder"]
    if here:
        original = path.resolve().relative_to(root.resolve())
        original = root / original
    else:
        original = folder / (title + path.suffix.lower())
    copy = original.with_name(original.name + ".ascii.txt") if here else folder / (title + ".ascii.txt")
    for spot in ([] if here else [original]) + [copy]:
        if spot.exists():
            raise Problem(f"{spot.relative_to(root)} already exists with other contents; choose another title")
    folder.mkdir(exist_ok=True)
    if not here:
        with open(original, "xb") as out:
            out.write(raw)
    with open(copy, "x", encoding="ascii") as out:
        out.write(plain)
    row = {"date": date, "from": to_ascii(request.get("from") or "")[0].strip(), "about": to_ascii(request.get("about") or title)[0].strip(),
           "file": str(original.relative_to(root)), "ascii": str(copy.relative_to(root)), "sha256": digest,
           "saved": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "read": how}
    with open(root / LEDGER, "a") as out:
        out.write(json.dumps(row) + "\n")
    write_index(root, rows + [row])
    answer = {"status": "saved", "file": row["file"], "ascii": row["ascii"], "how": how, "characters": len(plain)}
    if named:
        answer["no_plain_equal"] = sorted(set(named))[:10]
    if len(plain.strip()) < 25:
        answer["warning"] = "almost no text was found; check the original"
    return answer


def main():
    request = json.load(sys.stdin)
    if request["op"] == "root":
        root = find_root(request["cwd"])
        return {"root": str(root) if root else None, "folders": json.loads((root / MARKER).read_text())["folders"] if root else []}
    return {"stash": stash, "save": save}[request["op"]](request)


if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except Problem as problem:
        print(json.dumps({"error": str(problem)}))
