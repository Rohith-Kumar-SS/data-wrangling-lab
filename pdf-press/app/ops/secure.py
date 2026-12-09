"""18. Passwords and permissions."""
from __future__ import annotations

import secrets

from ..core import Job, ShelfFile, UserError
from .common import kv, pp_write, stats, table

PERMS = [  # (param key, label, pypdf flag name, pymupdf constant name)
    ("print", "Print", "PRINT", "PDF_PERM_PRINT"),
    ("print_hq", "Print in high quality", "PRINT_TO_REPRESENTATION", "PDF_PERM_PRINT_HQ"),
    ("copy", "Copy text and images", "EXTRACT", "PDF_PERM_COPY"),
    ("accessibility", "Read aloud / screen readers", "EXTRACT_TEXT_AND_GRAPHICS", "PDF_PERM_ACCESSIBILITY"),
    ("modify", "Edit content", "MODIFY", "PDF_PERM_MODIFY"),
    ("annotate", "Add comments", "ADD_OR_MODIFY", "PDF_PERM_ANNOTATE"),
    ("forms", "Fill in forms", "FILL_FORM_FIELDS", "PDF_PERM_FORM"),
    ("assemble", "Insert, rotate, delete pages", "ASSEMBLE_DOC", "PDF_PERM_ASSEMBLE"),
]


def protect(job: Job, f: ShelfFile, p: dict) -> dict:
    import pymupdf
    from pypdf import PdfReader, PdfWriter
    from pypdf.constants import UserAccessPermissions as UAP

    user_pw = p.get("user_password") or ""
    owner_pw = p.get("owner_password") or ""
    generated = False
    if not owner_pw:
        owner_pw = secrets.token_urlsafe(12)
        generated = True
    if owner_pw == user_pw and user_pw:
        raise UserError("Use different open and owner passwords, or the restrictions can be lifted with the open password.")
    algo = p.get("algorithm") or "AES-256"
    from .common import pp_reader

    r = pp_reader(job, f)
    flags = UAP.all()
    blocked = []
    for key, label, flag, _ in PERMS:
        if not p.get(key, key in ("print", "print_hq", "accessibility")):
            flags &= ~getattr(UAP, flag)
            blocked.append(label)
    with job.t.step("pypdf", f"PdfWriter.encrypt(user_password, owner_password, permissions_flag, algorithm='{algo}')",
                    "Encrypt the file and write the permission bits (/P)") as s:
        w = PdfWriter(clone_from=r)
        w.encrypt(user_password=user_pw, owner_password=owner_pw, permissions_flag=flags, algorithm=algo)
        s["detail"] = f"/P = {int(flags) - (1 << 32) if int(flags) >= 1 << 31 else int(flags)}"
    name = f"{f.stem}_protected.pdf"
    out = pp_write(job, w, name, name)
    with job.t.step("pymupdf", "pymupdf.open(protected) → needs_pass, authenticate(), permissions",
                    "Open the result like a viewer would and read back what's allowed") as s:
        d = pymupdf.open(job.path(name))
        needs = d.needs_pass
        if needs:
            d.authenticate(user_pw)
        perms = d.permissions
        rows = [[label, "Allowed" if perms & getattr(pymupdf, const) else "Blocked"] for _, label, _, const in PERMS]
        enc = (d.metadata or {}).get("encryption")
        d.close()
        s["detail"] = f"{sum(1 for x in rows if x[1] == 'Blocked')} actions blocked"
    with job.t.step("pypdf", "PdfReader(protected).decrypt(owner) → user_access_permissions", "Confirm the owner password unlocks it") as s:
        rr = PdfReader(job.path(name))
        res = rr.decrypt(owner_pw)
        s["detail"] = f"owner password → {res.name}"
    facts = {"Open password": "Required" if user_pw else "None — opens freely, restrictions still apply",
             "Owner password": ("Generated: " + owner_pw) if generated else "Set (hidden)", "Encryption": enc or algo,
             "Blocked": ", ".join(blocked) or "Nothing"}
    return {"summary": f"Encrypted with {algo}; {len(blocked)} action(s) blocked." + (" Owner password was generated — copy it from the results." if generated else ""),
            "views": [kv("Protection", facts), table("Read back by PyMuPDF", ["Action", "Status"], rows),
                      {"type": "note", "tone": "info", "text": "Restrictions are honoured by Acrobat, browsers and most viewers. They are a policy flag, not DRM — a determined tool can ignore them, while the open password truly encrypts the content."}]}


def unlock(job: Job, f: ShelfFile, p: dict) -> dict:
    from pypdf import PdfReader, PdfWriter

    pw = p.get("password") or ""
    with job.t.step("pypdf", "PdfReader(file).decrypt(password)", "Check the password against the file's encryption dictionary") as s:
        r = PdfReader(f.path)
        if not r.is_encrypted:
            raise UserError("This PDF isn't encrypted — nothing to unlock.")
        res = r.decrypt(pw)
        if not res:
            raise UserError("Wrong password. Try the open (user) password or the owner password.")
        s["detail"] = f"accepted as {res.name.lower()} password"
    with job.t.step("pypdf", "PdfWriter(clone_from=reader) — no encrypt()", "Copy every object out without encryption") as s:
        w = PdfWriter(clone_from=r)
        s["detail"] = f"{len(w.pages)} pages"
    out = pp_write(job, w, f"{f.stem}_unlocked.pdf", f"{f.stem}_unlocked.pdf")
    return {"summary": "Password removed; the copy opens and edits freely.", "views": [stats(("Pages", len(w.pages)), ("Encryption", "Removed")), {"type": "pdf", "fid": out["fid"]}]}
