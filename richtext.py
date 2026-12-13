"""把 iPhone 捷徑送來的「有格式內容」轉成純文字和 HTML。只用標準函式庫。

iPhone 剪貼簿裡如果是有格式的文字，捷徑「要求本文：檔案」送出來的可能是：
- RTF（Apple 產生的開頭是 {\\rtf1\\ansi\\ansicpg1252\\cocoartf...，中文寫成 \\uc0\\u20013 ）
- RTFD（RTF 加附件，壓成 zip，裡面有 TXT.rtf）
- HTML（Cocoa HTML Writer 或網頁）
- Safari 的 web archive（二進位 plist，裡面包著 HTML）
Content-Type 不一定可靠，所以主要看內容本身判斷。

parse_rtf() 把 RTF 拆成段落和帶格式的文字片段，rtf_to_text() 與 rtf_to_html() 都從這份結果產生，
所以純文字版和格式版的內容一定一致。
"""
import html as _html
import io
import plistlib
import re
import zipfile
from collections import Counter, namedtuple
from html import unescape
from html.parser import HTMLParser

MAX_UNZIP = 20_000_000
NBSP = chr(0xA0)


class RichTextError(ValueError):
    pass


# ======================================================================
# RTF
# ======================================================================

# 這些群組是設定或隱藏資料，不是要顯示的文字（fldinst 另外處理，用來抓超連結網址）
_RTF_SKIP = set("""
aftncn aftnsep aftnsepc annotation atnauthor atndate atnicn atnid atnparent atnref atntime atrfend
atrfstart author background bkmkend bkmkstart blipuid buptim category colorschememapping colortbl
comment company creatim datafield datastore defchp defpap do doccomm docvar dptxbxtext ebcend
ebcstart expandedcolortbl factoidname falt fchars ffdeftext ffentrymcr ffexitmcr ffformat
ffhelptext ffl ffname ffstattext file filetbl fldtype fname fontemb fontfile fonttbl
footer footerf footerl footerr footnote formfield ftncn ftnsep ftnsepc g generator gridtbl header
headerf headerl headerr hl hlfr hlinkbase hlloc hlsrc hsv htmltag info keycode keywords
latentstyles lchars levelnumbers leveltext lfolevel linkval list listlevel listname listoverride
listoverridetable listpicture liststylename listtable lsdlockedexcept macc maccPr mailmerge maln
malnScr manager margPr mbar mbarPr mbaseJc mbegChr mborderBox mborderBoxPr mbox mboxPr mchr mcount
mctrlPr md mdeg mdegHide mden mdiff mdPr me mendChr meqArr meqArrPr mf mfName mfPr mfunc mfuncPr
mgroupChr mgroupChrPr mgrow mhideBot mhideLeft mhideRight mhideTop mhtmltag mlim mlimloc mlimlow
mlimlowPr mlimupp mlimuppPr mm mmaddfieldname mmath mmathPict mmathPr mmaxdist mmc mmcJc
mmconnectstr mmconnectstrdata mmcPr mmcs mmdatasource mmheadersource mmmailsubject mmodso
mmodsofilter mmodsofldmpdata mmodsomappedname mmodsoname mmodsorecipdata mmodsosort mmodsosrc
mmodsotable mmodsoudl mmodsoudldata mmodsouniquetag mmPr mmquery mmr mnary mnaryPr mnoBreak mnum
mobjDist moMath moMathPara moMathParaPr mopEmu mphant mphantPr mplcHide mpos mr mrad mradPr mrPr
msepChr mshow mshp msPre msPrePr msSub msSubPr msSubSup msSubSupPr msSup msSupPr mstrikeBLTR
mstrikeH mstrikeTLBR mstrikeV msub msubHide msup msupHide mtransp mtype mvertJc mvfmf mvfml mvtof
mvtol mzeroAsc mzeroDesc mzeroWid nesttableprops nextfile nonesttables NeXTGraphic objalias objclass
objdata object objname objsect objtime oldcprops oldpprops oldsprops oldtprops oleclsid operator
panose password passwordhash pgp pgptbl picprop pict pn pnseclvl pntxta pntxtb printim private
propname protend protstart protusertbl pxe result revtbl revtim rsidtbl rxe shp shpgrp shpinst
shppict shprslt shptxt sn sp staticval stylesheet subject sv svb tc template themedata title txe
ud upr userprops wgrffmtfilter windowcaption writereservation writereservhash xe xform
xmlattrname xmlattrvalue xmlclose xmlname xmlnstbl xmlopen
""".split())

# 段落結束
_PARA_END = {"par", "sect", "page", "row", "nestrow"}
# 會產生文字的控制字
_RTF_CHARS = {
    "line": "\n", "tab": "\t", "cell": "\t", "nestcell": "\t",
    "emdash": chr(0x2014), "endash": chr(0x2013), "bullet": chr(0x2022),
    "lquote": chr(0x2018), "rquote": chr(0x2019), "ldblquote": chr(0x201C), "rdblquote": chr(0x201D),
    "emspace": " ", "enspace": " ", "qmspace": " ", "zwj": chr(0x200D), "zwnj": chr(0x200C),
}
_RTF_SYMBOLS = {"\\": "\\", "{": "{", "}": "}", "~": " ", "-": "", "_": "-"}
# Word 的項目符號用 Symbol 字型的 0xB7，用 cp1252 解出來是中間點
_BULLET_FIX = {chr(0xB7): chr(0x2022), chr(0xF0B7): chr(0x2022), chr(0xF0A7): chr(0x25AA)}

# 字型 \fcharset → Python 編碼
_DBCS = {"cp932", "cp936", "cp949", "cp950", "johab"}
_CHARSET_CP = {
    0: None, 1: None, 2: "cp1252", 77: "mac_roman", 128: "cp932", 129: "cp949", 130: "johab",
    134: "cp936", 136: "cp950", 161: "cp1253", 162: "cp1254", 163: "cp1258", 177: "cp1255",
    178: "cp1256", 186: "cp1257", 204: "cp1251", 222: "cp874", 238: "cp1250", 255: "cp437",
}
_MONO_NAME = re.compile(r"mono|menlo|courier|consolas|monaco|code|inconsolata", re.I)
_BOLD_NAME = re.compile(r"bold|semibold|heavy|black|demi", re.I)
_ITALIC_NAME = re.compile(r"italic|oblique", re.I)

_TOKEN = re.compile(
    r"\\([a-zA-Z]{1,32})(-?\d{1,10})? ?"    # 1,2 控制字（後面一個空白屬於控制字）
    r"|\\'([0-9a-fA-F]{2})"                  # 3   \'hh
    r"|\\(.)"                                 # 4   控制符號
    r"|([{}])"                                # 5   群組
    r"|[\r\n]+"                               #     原始換行不算內容
    r"|([^\\{}\r\n]+)",                       # 6   一般文字
    re.S,
)

# 一段文字的格式：粗體、斜體、底線、刪除線、顏色 (r,g,b)、字級（半點）、等寬字、連結、上下標
A = namedtuple("A", "b i u s color size mono link va")
_PLAIN_C = {"b": False, "i": False, "u": False, "s": False, "cf": 0, "fs": 24, "va": 0, "v": False}


def _balanced_group(s: str, start: int) -> str:
    depth = 0
    i = start
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return s[start:i + 1]
        i += 1
    return s[start:]


def _font_table(s: str) -> dict:
    """\\fN → {"cp": 編碼, "mono", "bold", "italic"}（後三個從字型名稱判斷）。"""
    m = re.search(r"\{\\fonttbl", s)
    if not m:
        return {}
    tbl = _balanced_group(s, m.start())
    out = {}
    for fm in re.finditer(r"\\f(\d+)(?![0-9a-zA-Z])((?:(?!\\f\d)[^;])*);", tbl):
        body = fm.group(2)
        cs = re.search(r"\\fcharset(\d+)", body)
        name = re.sub(r"\{\\\*[^{}]*\}", "", body)
        name = re.sub(r"\\'[0-9a-fA-F]{2}|\\[a-zA-Z]+-?\d* ?|[{}]", "", name).strip()
        out[int(fm.group(1))] = {
            "cp": _CHARSET_CP.get(int(cs.group(1))) if cs else None,
            "mono": bool(_MONO_NAME.search(name)),
            "bold": bool(_BOLD_NAME.search(name)),
            "italic": bool(_ITALIC_NAME.search(name)),
        }
    return out


def _color_table(s: str) -> list:
    m = re.search(r"\{\\colortbl", s)
    if not m:
        return []
    tbl = _balanced_group(s, m.start())[len("{\\colortbl"):-1]
    cols = []
    for entry in tbl.split(";")[:-1]:
        r, g, b = (re.search(r"\\%s(\d+)" % k, entry) for k in ("red", "green", "blue"))
        cols.append((int(r.group(1)), int(g.group(1)), int(b.group(1))) if r and g and b else None)
    return cols


def _cp_name(n: int) -> str:
    if n in (0, 65001):
        return "utf-8"
    if n == 10000:
        return "mac_roman"
    return f"cp{n}"


def _char_format(c: dict, word: str, arg) -> bool:
    on = arg is None or arg != "0"
    if word == "b":
        c["b"] = on
    elif word == "i":
        c["i"] = on
    elif word in ("strike", "striked"):
        c["s"] = on
    elif word == "ulnone":
        c["u"] = False
    elif word.startswith("ul") and not word.startswith("ulc"):
        c["u"] = on
    elif word == "cf":
        c["cf"] = int(arg or 0)
    elif word == "fs":
        c["fs"] = int(arg) if arg else 24
    elif word == "super":
        c["va"] = 1
    elif word == "sub":
        c["va"] = -1
    elif word == "nosupersub":
        c["va"] = 0
    elif word == "v":
        c["v"] = on
    elif word == "plain":
        c.update(_PLAIN_C)
    else:
        return False
    return True


def _decode_rtf_input(data) -> str:
    s = data.decode("latin-1") if isinstance(data, (bytes, bytearray)) else data
    s = s.lstrip(chr(0xFEFF))
    if s.startswith("\xef\xbb\xbf"):   # UTF-8 BOM 被當 latin-1 讀進來的樣子
        s = s[3:]
    if not s.lstrip().startswith("{\\rtf"):
        raise RichTextError("不是 RTF")
    return s


def parse_rtf(data) -> list:
    """回傳段落清單，每段是 (清單符號或 None, 清單層級, [(文字, A), ...])。"""
    s = _decode_rtf_input(data)

    m = re.search(r"\\ansicpg(\d+)", s[:2000])
    doc_cp = _cp_name(int(m.group(1))) if m else "cp1252"
    if re.search(r"\\mac(?![a-zA-Z])", s[:200]):
        doc_cp = "mac_roman"
    fonts = _font_table(s)
    colors = _color_table(s)
    md = re.search(r"\\deff(\d+)", s[:2000])

    paras = []
    runs = []
    mark = None
    ilvl = 0               # 清單層級：Apple 寫在項目符號前面，Word 寫在後面，所以段落結束時才採用
    pending = bytearray()  # 等待用字碼頁解碼的位元組
    pending_cp = doc_cp
    hi_sur = 0             # \u 寫出的 emoji 是兩個 UTF-16 代理字元，先記住前半

    # 群組狀態：skip 隱藏、uc 是 \u 後要略過幾個替代字、font 目前字型、list 收集 listtext、
    # cap 收集 fldinst（超連結指令）、field 目前欄位、link 目前連結、star 剛讀到 \*、c 字元格式
    stack = []
    st = {"skip": False, "uc": 1, "font": int(md.group(1)) if md else None, "list": None,
          "cap": None, "field": None, "link": None, "star": False, "c": dict(_PLAIN_C)}
    ucskip = 0
    first_in_group = False

    def attrs():
        c = st["c"]
        f = fonts.get(st["font"], {})
        col = colors[c["cf"]] if 0 < c["cf"] < len(colors) else None
        return A(c["b"] or f.get("bold", False), c["i"] or f.get("italic", False), c["u"], c["s"],
                 col, c["fs"], f.get("mono", False), st["link"], c["va"])

    def emit(t):
        if st["cap"] is not None:
            st["cap"].append(t)
        elif st["list"] is not None:
            st["list"].append(t)
        elif not st["c"]["v"]:
            runs.append((t, attrs()))

    def flush():
        nonlocal pending
        if pending:
            try:
                emit(bytes(pending).decode(pending_cp))
            except (UnicodeDecodeError, LookupError):
                emit(bytes(pending).decode("cp1252", "replace"))
            pending = bytearray()

    def cur_cp():
        return fonts.get(st["font"], {}).get("cp") or doc_cp

    def end_para():
        nonlocal runs, mark
        paras.append((mark, ilvl, runs))
        runs = []
        mark = None

    pos, n = 0, len(s)
    while pos < n:
        mt = _TOKEN.match(s, pos)
        if not mt:  # 理論上不會發生；保險起見略過一個字元
            pos += 1
            continue
        pos = mt.end()
        word, arg, hexd, sym, brace, text = mt.groups()

        if text is not None and pending and not st["skip"] and ucskip == 0 and pending_cp in _DBCS:
            # 雙位元組字碼頁（Big5、GBK…）的第二個位元組若是 ASCII，Word 會直接寫字元，例如 一 = \'a4@
            try:
                bytes(pending).decode(pending_cp)
            except UnicodeDecodeError:
                trail = text[0]
                if ord(trail) < 0x80:
                    try:
                        (bytes(pending) + trail.encode("latin-1")).decode(pending_cp)
                        pending.append(ord(trail))
                        text = text[1:]
                    except UnicodeDecodeError:
                        pass
            if not text:
                continue

        if hexd is not None:
            if st["skip"]:
                continue
            if ucskip > 0:
                ucskip -= 1
                continue
            cp = cur_cp()
            if pending and cp != pending_cp:
                flush()
            pending_cp = cp
            pending.append(int(hexd, 16))
            continue

        flush()

        if st["star"] and word is None:   # \* 後面不是控制字，整個群組當隱藏
            st["star"] = False
            st["skip"] = True

        if brace == "{":
            ucskip = 0
            stack.append(st)
            st = dict(st, c=dict(st["c"]), star=False)
            first_in_group = True
            continue
        if brace == "}":
            ucskip = 0
            if stack:
                parent = stack[-1]
                if st["list"] is not None and parent["list"] is None:
                    # listtext 群組結束：「•」或「1.」就是這一段的清單符號
                    mk = "".join(st["list"]).strip()
                    mk = _BULLET_FIX.get(mk, mk)
                    if mk:
                        mark = mk
                if st["cap"] is not None and parent["cap"] is None and st["field"] is not None:
                    hm = re.search(r'HYPERLINK\s+"([^"]*)"', "".join(st["cap"]))
                    if hm:
                        st["field"]["url"] = hm.group(1).strip()
                st = stack.pop()
            first_in_group = False
            continue

        if word is not None:
            ucskip = 0
            was_first = first_in_group
            first_in_group = False
            if st["star"]:
                st["star"] = False
                if word == "fldinst" and not st["skip"]:
                    st["cap"] = []
                else:
                    st["skip"] = True
                continue
            if word == "bin" and arg:  # 二進位資料，直接跳過
                pos += max(0, int(arg))
                continue
            if word == "fldinst":
                if not st["skip"]:
                    st["cap"] = []
                continue
            if word in _RTF_SKIP:
                st["skip"] = True
                continue
            if word == "uc" and arg is not None:
                st["uc"] = max(0, int(arg))
                continue
            if word == "f" and arg is not None:
                st["font"] = int(arg)
                continue
            if word == "pard":
                ilvl = 0
                continue
            if word == "ilvl" and arg is not None:
                ilvl = max(0, int(arg))
                continue
            if word in ("listtext", "pntext") and was_first:
                st["list"] = []
                continue
            if st["skip"]:
                continue
            if word == "field":
                st["field"] = {"url": None}
                continue
            if word == "fldrslt":
                st["link"] = (st["field"] or {}).get("url")
                continue
            if _char_format(st["c"], word, arg):
                continue
            if word == "u" and arg is not None:
                v = int(arg)
                if v < 0:
                    v += 65536
                ucskip = st["uc"]
                if 0xD800 <= v <= 0xDBFF:
                    hi_sur = v
                    continue
                if 0xDC00 <= v <= 0xDFFF:
                    if hi_sur:
                        emit(chr(0x10000 + ((hi_sur - 0xD800) << 10) + (v - 0xDC00)))
                    hi_sur = 0
                    continue
                hi_sur = 0
                emit(chr(v))
                continue
            if word in _PARA_END:
                if st["list"] is None and st["cap"] is None:
                    end_para()
                continue
            if word in _RTF_CHARS:
                emit(_RTF_CHARS[word])
            continue

        if sym is not None:
            ucskip = 0
            if sym == "*":
                st["star"] = True
                first_in_group = False
                continue
            if st["skip"]:
                continue
            if sym in ("\n", "\r"):      # 反斜線加換行等於 \par（Apple 都這樣寫）
                if st["list"] is None and st["cap"] is None:
                    end_para()
                continue
            if sym in _RTF_SYMBOLS:
                emit(_RTF_SYMBOLS[sym])
            continue

        if text is not None:
            if st["skip"]:
                continue
            first_in_group = False
            if ucskip > 0:
                k = min(ucskip, len(text))
                text = text[k:]
                ucskip -= k
                if not text:
                    continue
            # RTF 應該是 7 位元；萬一夾了 8 位元原始字元，照字碼頁解
            for part in re.split(r"([\x80-\xff]+)", text):
                if not part:
                    continue
                if ord(part[0]) >= 0x80:
                    pending_cp = cur_cp()
                    pending.extend(part.encode("latin-1"))
                    flush()
                else:
                    emit(part)

    flush()
    if runs or mark:
        end_para()
    return paras


def _paras_to_text(paras) -> str:
    lines = []
    for mk, lvl, runs in paras:
        t = "".join(t for t, _ in runs)
        if mk:
            t = "  " * lvl + mk + " " + t
        lines.append(t)
    return _tidy("\n".join(lines))


def rtf_to_text(data) -> str:
    return _paras_to_text(parse_rtf(data))


# ---------- RTF → HTML（給瀏覽器、Gmail、Notion 這類只吃 HTML 格式的地方） ----------

_SAFE_URL = re.compile(r"^(https?:|mailto:|tel:)", re.I)


def _lum(rgb) -> float:
    r, g, b = rgb
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255


def _runs_html(runs, base) -> str:
    merged = []
    for t, a in runs:
        if merged and merged[-1][1] == a:
            merged[-1][0] += t
        else:
            merged.append([t, a])
    parts = []
    for t, a in merged:
        h = _html.escape(t, quote=False).replace(NBSP, "&nbsp;").replace("\t", "&nbsp;" * 4)
        h = re.sub(r"(?<= ) ", "&nbsp;", h).replace("\n", "<br>")
        if a.mono:
            h = '<code style="font-family:Consolas,Menlo,monospace">' + h + "</code>"
        if a.va > 0:
            h = "<sup>" + h + "</sup>"
        elif a.va < 0:
            h = "<sub>" + h + "</sub>"
        if a.s:
            h = "<s>" + h + "</s>"
        if a.u and not a.link:
            h = "<u>" + h + "</u>"
        if a.i:
            h = "<i>" + h + "</i>"
        if a.b:
            h = "<b>" + h + "</b>"
        style = []
        # 接近黑或白的字色不帶（深色背景的程式裡會看不到），其他顏色照原樣
        if a.color and not a.link and 0.12 <= _lum(a.color) <= 0.85:
            style.append("color:#%02x%02x%02x" % a.color)
        # 字級只帶「跟內文不一樣」的部分，用倍數表示，貼到哪裡都跟著那邊的內文大小
        if base and a.size and abs(a.size - base) >= 2 and t.strip():
            style.append(f"font-size:{a.size / base:.3g}em")
        if style:
            h = f'<span style="{";".join(style)}">{h}</span>'
        if a.link and _SAFE_URL.match(a.link):
            h = f'<a href="{_html.escape(a.link, quote=True)}">{h}</a>'
        parts.append(h)
    return "".join(parts)


def _paras_to_html(paras) -> str:
    sizes = Counter()
    for _, _, runs in paras:
        for t, a in runs:
            k = len(t.strip())
            if k:
                sizes[a.size] += k
    base = sizes.most_common(1)[0][0] if sizes else 24

    out = []
    stack = []  # [清單標籤, 這一層的 <li> 開著沒]

    def close_to(depth):
        while len(stack) > depth:
            tag, li_open = stack.pop()
            if li_open:
                out.append("</li>")
            out.append(f"</{tag}>")

    for mk, lvl, runs in paras:
        body = _runs_html(runs, base)
        if not mk:
            close_to(0)
            out.append('<p style="margin:0">' + (body or "<br>") + "</p>")
            continue
        num = re.fullmatch(r"\(?(\d+)[.)]?\)?", mk)
        alpha = re.fullmatch(r"\(?([a-zA-Z])[.)]\)?", mk)
        tag = "ol" if (num or alpha) else "ul"
        close_to(lvl + 1)
        if len(stack) == lvl + 1:
            if stack[-1][0] != tag:
                close_to(lvl)
            elif stack[-1][1]:
                out.append("</li>")
                stack[-1][1] = False
        while len(stack) < lvl + 1:
            if stack and not stack[-1][1]:
                out.append("<li>")
                stack[-1][1] = True
            extra = ""
            if len(stack) == lvl and num and int(num.group(1)) != 1:
                extra += f' start="{int(num.group(1))}"'
            if len(stack) == lvl and alpha:
                extra += ' type="a"' if alpha.group(1).islower() else ' type="A"'
            out.append(f'<{tag}{extra} style="margin-top:0;margin-bottom:0">')
            stack.append([tag, False])
        out.append("<li>" + body)
        stack[-1][1] = True
    close_to(0)
    return "\n".join(out)


def rtf_to_html(data) -> str:
    return _paras_to_html(parse_rtf(data))


def rtf_convert(data):
    """一次解析，回傳 (純文字, HTML 片段)。"""
    paras = parse_rtf(data)
    return _paras_to_text(paras), _paras_to_html(paras)


# ---------- Windows 剪貼簿的 HTML Format ----------

def cf_html(fragment: str, head: str = "") -> bytes:
    """包成 Windows 剪貼簿的 HTML Format（前面要有標頭，寫明各段的位元組位置）。"""
    pre = '<html><head><meta charset="utf-8">' + head + "</head><body>\r\n<!--StartFragment-->"
    post = "<!--EndFragment-->\r\n</body></html>"
    tmpl = "Version:0.9\r\nStartHTML:{:010d}\r\nEndHTML:{:010d}\r\nStartFragment:{:010d}\r\nEndFragment:{:010d}\r\n"
    hlen = len(tmpl.format(0, 0, 0, 0))
    pre_b, frag_b, post_b = pre.encode("utf-8"), fragment.encode("utf-8"), post.encode("utf-8")
    start_frag = hlen + len(pre_b)
    end_frag = start_frag + len(frag_b)
    end_html = end_frag + len(post_b)
    return tmpl.format(hlen, end_html, start_frag, end_frag).encode("ascii") + pre_b + frag_b + post_b


# ======================================================================
# HTML
# ======================================================================

_BLOCK = {
    "address", "article", "aside", "blockquote", "dd", "details", "div", "dl", "dt", "fieldset",
    "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr",
    "li", "main", "nav", "ol", "pre", "section", "summary", "table", "tbody", "tfoot", "thead",
    "tr", "ul", "caption",
}
_SKIP_TAGS = {"script", "style", "head", "title", "noscript", "template", "svg", "math", "object"}


class _HTMLText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []    # 字串，或 int = 需要的換行數
        self.skip = 0
        self.pre = 0
        self.lists = []    # ["ul", 0] / ["ol", n]
        self.cell_index = []

    def brk(self, n=1):
        self.items.append(n)

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self.skip += 1
            return
        if self.skip:
            return
        a = dict(attrs)
        if tag == "br":
            self.items.append("\n")
        elif tag == "p":
            # Apple 的 HTML 每一行都是一個 <p>，只換一行，否則每行之間都會多一個空行
            self.brk(1)
        elif tag in ("ul", "ol"):
            start = 1
            if tag == "ol":
                try:
                    start = int(a.get("start") or 1)
                except ValueError:
                    start = 1
            self.lists.append([tag, start - 1])
            self.brk()
        elif tag == "li":
            self.brk()
            depth = max(0, len(self.lists) - 1)
            if self.lists and self.lists[-1][0] == "ol":
                self.lists[-1][1] += 1
                mark = f"{self.lists[-1][1]}."
            else:
                mark = "\u2022"
            self.items.append(("raw", "  " * depth + mark + " "))
        elif tag == "tr":
            self.brk()
            self.cell_index.append(0)
        elif tag in ("td", "th"):
            if self.cell_index:
                if self.cell_index[-1] > 0:
                    self.items.append(("raw", "\t"))
                self.cell_index[-1] += 1
        elif tag == "pre":
            self.brk()
            self.pre += 1
        elif tag in _BLOCK:
            self.brk()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in ("br", "hr", "img", "input", "meta", "link"):
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag == "p":
            self.brk(1)
        elif tag in ("ul", "ol"):
            if self.lists:
                self.lists.pop()
            self.brk()
        elif tag == "tr":
            if self.cell_index:
                self.cell_index.pop()
            self.brk()
        elif tag == "pre":
            self.pre = max(0, self.pre - 1)
            self.brk()
        elif tag in _BLOCK:
            self.brk()

    def handle_data(self, data):
        if self.skip or not data:
            return
        if self.pre:
            self.items.append(("raw", data))
        else:
            self.items.append(re.sub(r"[ \t\n\r\f]+", " ", data))

    def text(self) -> str:
        out = []
        need = 0          # 待補的換行數
        started = False

        def ends_ws():
            return not out or out[-1][-1:] in (" ", "\n", "\t")

        def flush_breaks():
            if need and started:
                if out:
                    out[-1] = out[-1].rstrip(" ")
                trailing = len(out[-1]) - len(out[-1].rstrip("\n")) if out else 0
                out.append("\n" * max(0, need - trailing))

        for it in self.items:
            if isinstance(it, int):
                need = max(need, it)
                continue
            raw = isinstance(it, tuple)
            t = it[1] if raw else it
            if t == "\n":   # <br>
                flush_breaks()
                if out:
                    out[-1] = out[-1].rstrip(" ")
                out.append("\n")
                need = 0
                started = True
                continue
            if not raw:
                if need or ends_ws():
                    t = t.lstrip(" ")
                if not t:
                    continue
            flush_breaks()
            need = 0
            out.append(t)
            started = True
        return "".join(out)


def _strip_cf_html(s: str) -> str:
    # Windows 剪貼簿的 HTML Format 會在前面加 Version:/StartHTML: 標頭
    if s.startswith("Version:") and "StartFragment" in s[:400]:
        a = s.find("<!--StartFragment-->")
        b = s.find("<!--EndFragment-->")
        if a != -1 and b != -1:
            return s[a + len("<!--StartFragment-->"):b]
        i = s.lower().find("<html")
        if i != -1:
            return s[i:]
    return s


def html_to_text(html: str) -> str:
    src = _strip_cf_html(html)
    p = _HTMLText()
    p.feed(src)
    p.close()
    text = _tidy(p.text())
    if not text and re.search(r">[^<\s]", src):
        # 標籤沒關好（例如 <head> 沒結束）把內容全吃掉時，退回只拿掉標籤
        body = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", src)
        text = _tidy(re.sub(r"[ \t]+", " ", unescape(re.sub(r"(?s)<[^>]*>", " ", body))))
    return text


# ======================================================================
# HTML → 剪貼簿用的 HTML（拿掉危險的東西，把 <style> 裡的 class 樣式寫進標籤）
# ======================================================================

_KEEP_PROPS = {"color", "background-color", "font-weight", "font-style", "text-decoration",
               "text-decoration-line", "vertical-align", "margin", "margin-top", "margin-bottom"}


def _css_lum(v: str):
    v = v.strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", v)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return _lum((int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))
    m = re.fullmatch(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+).*\)", v)
    if m:
        return _lum(tuple(int(x) for x in m.groups()))
    return None


def _keep_decl(decl: str) -> str:
    out = []
    for part in decl.split(";"):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        k, v = k.strip().lower(), v.strip()
        if k == "font":   # Apple 寫成 font: bold 14.0px 'PingFang TC'
            if re.search(r"\bbold\b|\b[6-9]00\b", v):
                out.append("font-weight:bold")
            if re.search(r"\bitalic\b|\boblique\b", v):
                out.append("font-style:italic")
            continue
        if k not in _KEEP_PROPS or re.search(r"expression|url\(|[<>\"]", v, re.I):
            continue
        if k in ("color", "background-color"):
            lum = _css_lum(v)
            if lum is not None and (lum < 0.12 or lum > 0.85):
                continue
        out.append(f"{k}:{v}")
    return ";".join(out)


def _class_rules(src: str) -> dict:
    rules = {}
    for block in re.findall(r"(?is)<style\b[^>]*>(.*?)</style\s*>", src):
        block = re.sub(r"(?s)/\*.*?\*/", "", block)
        for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", block):
            keep = _keep_decl(decl)
            if not keep:
                continue
            for one in sel.split(","):
                mm = re.fullmatch(r"\s*([a-zA-Z0-9]*)\.([\w-]+)\s*", one)
                if mm:
                    rules[(mm.group(1).lower(), mm.group(2))] = keep
    return rules


def _inline_classes(body: str, rules: dict) -> str:
    def repl(m):
        tag, attrs = m.group(1), m.group(2)
        cm = re.search(r"""\bclass\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", attrs)
        if not cm:
            return m.group(0)
        classes = (cm.group(1) or cm.group(2) or cm.group(3) or "").split()
        decls = [d for d in (rules.get((tag.lower(), c)) or rules.get(("", c)) for c in classes) if d]
        if not decls:
            return m.group(0)
        style = ";".join(decls)
        sm = re.search(r'\bstyle\s*=\s*"([^"]*)"', attrs)
        if sm:
            attrs = attrs[:sm.start()] + f'style="{style};{sm.group(1)}"' + attrs[sm.end():]
        else:
            closing = "/" if attrs.rstrip().endswith("/") else ""
            attrs = (attrs.rstrip()[:-1] if closing else attrs) + f' style="{style}"' + (" /" if closing else "")
        return f"<{tag}{attrs}>"
    return re.sub(r"<([a-zA-Z][a-zA-Z0-9]*)(\s[^<>]*)>", repl, body)


_ATTR = re.compile(r"""([a-zA-Z:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""")
_COPIED_HTML = re.compile(r"cocoa html writer|apple-interchange-newline|<!--startfragment-->", re.I)


def _tag_attrs(tag: str) -> dict:
    return {m.group(1).lower(): unescape(m.group(2) or m.group(3) or m.group(4) or "") for m in _ATTR.finditer(tag)}


def downloaded_page(src: str):
    """判斷是不是「整個網頁」：iPhone 剪貼簿裡是連結時，捷徑會把連結指向的網頁下載下來送出。
    複製一段文字產生的 HTML 不會有 <script>、canonical 這些東西。
    回傳 None（不是整個網頁），或 {"url": 網址或 None, "title": 標題}。"""
    head = src[:300_000]
    low = head.lower()
    if "<html" not in low or _COPIED_HTML.search(head):
        return None
    if not re.search(r"<script\b|rel\s*=\s*[\"']?canonical|og:url", low):
        return None
    url = None
    for tag in re.findall(r"(?i)<link\b[^>]*>", head):
        a = _tag_attrs(tag)
        if "canonical" in a.get("rel", "").lower().split():
            url = a.get("href")
            break
    if not url:
        for tag in re.findall(r"(?i)<meta\b[^>]*>", head):
            a = _tag_attrs(tag)
            if a.get("property", a.get("name", "")).lower() == "og:url":
                url = a.get("content")
                break
    url = (url or "").strip()
    if not re.fullmatch(r"https?://[^\s<>\"]{1,2000}", url):
        url = None
    m = re.search(r"(?is)<title\b[^>]*>(.*?)</title\s*>", head)
    title = re.sub(r"\s+", " ", unescape(m.group(1))).strip()[:120] if m else ""
    return {"url": url, "title": title}


def html_fragment(src: str) -> str:
    """把收到的 HTML 整理成可以放進剪貼簿的片段。"""
    src = _strip_cf_html(src)
    rules = _class_rules(src)
    m = re.search(r"(?is)<body\b[^>]*>(.*?)(?:</body\s*>|$)", src)
    body = m.group(1) if m else re.sub(r"(?is)<head\b.*?</head\s*>", "", src)
    body = re.sub(r"(?is)<(script|style|iframe|object|embed|noscript|template)\b.*?</\1\s*>", "", body)
    body = re.sub(r"(?is)</?(script|style|iframe|object|embed|noscript|template|link|meta|base|html|head|body|title)\b[^>]*>",
                  "", body)
    body = re.sub(r"""(?i)\s+on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", "", body)
    body = re.sub(r"""(?i)\b(href|src)\s*=\s*(["']?)\s*(?:javascript|vbscript):[^"'>]*\2""", r'\1="#"', body)
    # 圖片只留網路上的或內嵌的（file:、相對路徑在電腦上都是壞圖）
    body = re.sub(r"""(?is)<img\b(?![^>]*\bsrc\s*=\s*["']?\s*(?:https?:|data:image/))[^>]*>""", "", body)
    if rules:
        body = _inline_classes(body, rules)
    return body.strip()


# ======================================================================
# 其他容器（Safari 網頁封存、RTFD）→ 拆出裡面的 RTF / HTML / 文字
# ======================================================================

def webarchive_inner(data: bytes):
    """回傳 ("rtf"|"html"|"text", 字串)。"""
    try:
        pl = plistlib.loads(data)
    except Exception:
        raise RichTextError("看不懂這個 Apple 封存格式")
    main = pl.get("WebMainResource") if isinstance(pl, dict) else None
    if not isinstance(main, dict) or not isinstance(main.get("WebResourceData"), (bytes, bytearray)):
        raise RichTextError("看不懂這個 Apple 封存格式")
    raw = bytes(main["WebResourceData"])
    enc = main.get("WebResourceTextEncodingName") or "utf-8"
    mime = (main.get("WebResourceMIMEType") or "text/html").lower()
    try:
        s = raw.decode(enc)
    except (LookupError, UnicodeDecodeError):
        s = raw.decode("utf-8", "replace")
    if "rtf" in mime or s.lstrip().startswith("{\\rtf"):
        return "rtf", s
    if "html" in mime:
        return "html", s
    return "text", s


def rtfd_inner(data: bytes):
    """回傳 ("rtf"|"html"|"text", 字串)。附件圖片不帶。"""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise RichTextError("壓縮檔損毀")
    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir() and i.file_size <= MAX_UNZIP]
        for want in ("txt.rtf", ".rtf", ".html", ".htm", ".txt"):
            for info in infos:
                if info.filename.lower().endswith(want):
                    b = zf.read(info)
                    if want.endswith("rtf"):
                        return "rtf", b.decode("latin-1")
                    s = b.decode("utf-8-sig", "replace")
                    return ("html" if "htm" in want else "text"), s
    raise RichTextError("壓縮檔裡沒有文字")


def webarchive_to_text(data: bytes) -> str:
    kind, s = webarchive_inner(data)
    return rtf_to_text(s) if kind == "rtf" else html_to_text(s) if kind == "html" else _tidy(s)


def rtfd_zip_to_text(data: bytes) -> str:
    kind, s = rtfd_inner(data)
    return rtf_to_text(s) if kind == "rtf" else html_to_text(s) if kind == "html" else _tidy(s)


# ======================================================================
# 共用
# ======================================================================

def _tidy(t: str) -> str:
    t = t.replace("\r\n", "\n").replace("\r", "\n").replace(NBSP, " ")
    t = t.replace(chr(0x2028), "\n").replace(chr(0x2029), "\n")
    t = "\n".join(line.rstrip(" ") for line in t.split("\n"))
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip("\n")


def looks_like_rtf(b: bytes) -> bool:
    if b.startswith(b"\xef\xbb\xbf"):
        b = b[3:]
    return b.lstrip()[:5] == b"{\\rtf"


def looks_like_html(s: str) -> bool:
    head = s.lstrip()[:200].lower()
    return head.startswith(("<!doctype html", "<html", "<meta ", "<meta>", "<body")) or \
        (head.startswith("version:") and "starthtml" in head)
