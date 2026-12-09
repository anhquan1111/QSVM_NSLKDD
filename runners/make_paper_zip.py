"""Dong goi bai de tai len Overleaf.

    python runners/make_paper_zip.py            # dong goi ca hai
    python runners/make_paper_zip.py paper3     # chi bai hoi nghi
    python runners/make_paper_zip.py paper2     # chi Paper 2 dung lai

May nay khong co LaTeX nen bai phai compile tren Overleaf.

Ba phep tu kiem (truoc nam trong `make_overleaf_zip.py`, da go 09-12):
  1. goi phai co DUNG MOT file mang \\documentclass;
  2. moi \\input tro toi mot file CO TRONG GOI;
  3. moi \\includegraphics cung vay.
Phep thu hai chinh la cai bat duoc loi "File preamble.tex not found" hoi
dong goi paper 1.
"""

from __future__ import annotations

import sys
from pathlib import Path

import io
import re
import zipfile

# 09-12: sau phep kiem duoi day truoc nam trong make_overleaf_zip.py (dong goi
# ban TETC cua Paper 1); file do da go cung paper/paper1/, nen chep sang day.
BS = chr(92)


def strip_comments(text: str) -> str:
    """Bo phan sau dau % chua duoc escape. Mot cau chu thich nhac toi
    \\documentclass khong duoc tinh la mot tai lieu that."""
    return re.sub(r"(?<!" + BS + BS + r")%.*", "", text)


def inputs_recursive(path: Path, seen: set[Path],
                     base: Path) -> list[Path]:
    out: list[Path] = []
    text = io.open(path, encoding="utf-8").read()
    # LaTeX phan giai \input theo thu muc TAI LIEU CHINH, khong theo thu muc
    # cua file chua lenh -- nen \input{figs_revision/x} viet trong sections/
    # van tro toi paper/paper1/figs_revision/x.
    for t in re.findall(BS + BS + r"input\{([^}]*)\}", text):
        for cand in (base / t, base / (t + ".tex"),
                     path.parent / t, path.parent / (t + ".tex")):
            if cand.exists():
                if cand not in seen:
                    seen.add(cand)
                    out.append(cand)
                    out += inputs_recursive(cand, seen, base)
                break
        else:
            print(f"  CANH BAO: khong tim thay \\input{{{t}}}")
    return out


def graphics_of(files: list[Path], base: Path) -> list[Path]:
    out: list[Path] = []
    for f in files:
        text = io.open(f, encoding="utf-8").read()
        for g in re.findall(BS + BS + r"includegraphics(?:\[[^\]]*\])?\{([^}]*)\}",
                            text):
            p = base / g
            if not p.exists() and not p.suffix:
                p = p.with_suffix(".pdf")
            if p.exists():
                if p not in out:
                    out.append(p)
            else:
                print(f"  CANH BAO: thieu hinh {g}")
    return out


def write_zip(zip_path: Path, files: list[Path], head: str, tail: str = "",
              *, base: Path) -> None:
    listing = []
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            arc = f.relative_to(base).as_posix()
            # Dong nhat ve LF: checkout tren Windows co the cho CRLF con
            # Overleaf chay Linux.
            if f.suffix == ".tex":
                z.writestr(arc, f.read_bytes().replace(b"\r\n", b"\n"))
            else:
                z.write(f, arc)
            listing.append(f"- `{arc}`  ({f.stat().st_size / 1024:.0f} KB)")
        z.writestr("README.md", head + "\n".join(listing) + "\n" + tail)


def check_one_documentclass(zip_path: Path) -> bool:
    """Overleaf chon Main document bang cach do \\documentclass. Goi co hai file
    nhu vay thi no co the chon nham -- dung cai loi da xay ra."""
    with zipfile.ZipFile(zip_path) as z:
        hits = [n for n in z.namelist() if n.endswith(".tex")
                and re.search(BS + BS + r"documentclass",
                              strip_comments(z.read(n).decode("utf-8")))]
    if len(hits) != 1:
        print(f"  LOI: {zip_path.name} co {len(hits)} file \\documentclass: {hits}")
        return False
    return True


def check_inputs_resolve(zip_path: Path) -> bool:
    """Moi \\input trong goi phai tro toi mot file CO TRONG GOI. Day chinh la
    phep kiem bat duoc 'File preamble.tex not found'."""
    ok = True
    with zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())
        for n in sorted(x for x in names if x.endswith(".tex")):
            for t in re.findall(BS + BS + r"input\{([^}]*)\}",
                                z.read(n).decode("utf-8")):
                if t not in names and t + ".tex" not in names:
                    print(f"  LOI: {zip_path.name}: {n} goi \\input{{{t}}} "
                          f"nhung goi khong co file do")
                    ok = False
    return ok


def check_graphics_resolve(zip_path: Path) -> bool:
    ok = True
    with zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())
        for n in sorted(x for x in names if x.endswith(".tex")):
            for g in re.findall(BS + BS + r"includegraphics(?:\[[^\]]*\])?\{([^}]*)\}",
                                z.read(n).decode("utf-8")):
                if g not in names and not any(
                        g + ext in names for ext in (".pdf", ".png", ".jpg")):
                    print(f"  LOI: {zip_path.name}: thieu hinh {g}")
                    ok = False
    return ok


ROOT = Path(__file__).resolve().parents[1]

PAPERS = {
    "paper3": dict(
        dir="paper/paper3_aicon", main="main.tex", zip="AICON2026_paper3.zip",
        cls="llncs.cls (Springer LNCS/LNICST)",
        notes=(
            "## Truoc khi nop qua EAI Confy+\n\n"
            "- Giu `\\anonymoustrue` trong `main.tex` -- Confy+ bat buoc PDF an danh.\n"
            "- Thay dia chi kho ma bang mot mirror an danh\n"
            "  (`anonymous.4open.science`): repo that mang ten tac gia.\n"
            "- Khai xung dot loi ich: ba chair cua session deu la dong tac gia paper 1.\n"
        ),
        checks=("make_paper3_figures", "make_paper3_tables", "audit_paper3"),
    ),
    "paper2": dict(
        dir="paper/paper2_rebuild", main="main.tex",
        zip="Paper2_rebuild.zip",
        cls="IEEEtran.cls",
        notes=(
            "## Con phai lam truoc khi nop\n\n"
            "- Viet prose o cac cho `% TODO` (mo bai, ket luan, chi tiet setup).\n"
            "- Dien `thebibliography` -- giu danh muc cua ban da nop IJNM.\n"
            "- Gui thay duyet: ban nay DOI TRUC chu dao so voi ban da nop.\n"
        ),
        checks=("make_p2_rebuild_figures", "make_p2_rebuild_tables",
                "audit_p2_rebuild", "verify_rare_identity"),
    ),
}

HEAD = """\
# {title}

## Cach tai len

1. Overleaf -> **New Project** -> **Upload Project** -> chon file zip nay.
2. Bam **Recompile**. Xong.

Compiler: **pdfLaTeX**. `{cls}` co san tren Overleaf nen khong dong goi kem.

**Dung keo zip nay tha vao mot project Overleaf DANG CO.** Overleaf se giai
nen vao mot thu muc con, roi `main.tex` va cac thu muc con nam khac cho nhau
va bao thieu file. Phai la project MOI.

{notes}
## Danh muc file

"""


def pack(key: str) -> bool:
    cfg = PAPERS[key]
    paper = ROOT / cfg["dir"]
    src = paper / cfg["main"]
    if not src.exists():
        print(f"  LOI: khong co {src.relative_to(ROOT).as_posix()}")
        return False

    out_dir = paper / "dist"
    out_dir.mkdir(parents=True, exist_ok=True)
    tex = [src] + inputs_recursive(src, {src}, base=paper)
    figs = graphics_of(tex, base=paper)
    files = tex + figs

    tail = ("\n\n## Kiem trong repo truoc khi gui di\n\n"
            + "".join(f"    python runners/{c}.py\n" for c in cfg["checks"])
            + f"    python runners/check_latex.py {cfg['dir']}/{cfg['main']}\n")
    head = HEAD.format(title=cfg["zip"].replace(".zip", ""),
                       cls=cfg["cls"], notes=cfg["notes"])

    zp = out_dir / cfg["zip"]
    write_zip(zp, files, head, tail, base=paper)
    ok = (check_one_documentclass(zp) and check_inputs_resolve(zp)
          and check_graphics_resolve(zp))
    print(f"  {'OK ' if ok else 'LOI'}  {zp.relative_to(ROOT).as_posix():44s} "
          f"{len(tex)} .tex + {len(figs)} hinh, {zp.stat().st_size / 1024:>5.0f} KB")
    return ok


def main() -> int:
    keys = sys.argv[1:] or list(PAPERS)
    bad = [k for k in keys if k not in PAPERS]
    if bad:
        print(f"  LOI: khong biet {bad}; chon trong {list(PAPERS)}")
        return 1
    ok = all(pack(k) for k in keys)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
