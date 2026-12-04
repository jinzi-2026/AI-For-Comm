# -*- coding: utf-8 -*-
"""报告路由 — 报告列表、在线查看、下载"""
import os
import glob
from datetime import datetime
from flask import Blueprint, render_template, send_file, abort, jsonify

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUTPUTS_DIR = os.path.join(PROJECT_ROOT, "outputs")

report_bp = Blueprint("report", __name__)

# 报告文件名有两种前缀：generate_research_report 走 research_*，早期/被中断的
# 流程会落到 report_*。原先只匹配前者，后者在列表页和 API 里都不可见。
_REPORT_GLOBS = ("research_*.html", "report_*.html")

# LaTeX 出口落在 outputs/latex_<ts>/ 子目录，与 HTML 平级列出才算完整
_ARTIFACT_GLOBS = (os.path.join("latex_*", "report.pdf"),
                   os.path.join("latex_*", "report.tex"))

# 可下载的产物类型白名单：relpath 虽已做目录包含检查，但显式限定扩展名可以挡住
# outputs 下任何将来新增的非报告文件被当作下载目标。
_ARTIFACT_EXT = {".pdf": "application/pdf",
                 ".tex": "text/plain; charset=utf-8",
                 ".png": "image/png"}

# 列表页与 API 必须用同一个上限：否则页面显示 20+ 条、API 只回 20 条，
# 前端拿 API 做增量刷新时会把多出来的条目抹掉。
_REPORT_LIMIT = 20

# 报告渲染出的 HTML 可能很大且每次生成都换文件，缓存住只会看到旧内容。
_NO_CACHE = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
}


def _list_reports(limit=None):
    """按修改时间倒序列出 outputs 下的报告 HTML。"""
    found = []
    for pattern in _REPORT_GLOBS:
        found += glob.glob(os.path.join(OUTPUTS_DIR, pattern))
    # 按 mtime 排序而非文件名：序号进制不同（10 与 9 比较）会让排序错位。
    paths = sorted(set(found), key=os.path.getmtime, reverse=True)
    if limit is not None:
        paths = paths[:limit]
    out = []
    for fp in paths:
        fname = os.path.basename(fp)
        mtime = os.path.getmtime(fp)
        out.append({
            "filename": fname,
            "size_kb": round(os.path.getsize(fp) / 1024, 1),
            "mtime": mtime,
            "time_str": datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M"),
            "url": f"/reports/view/{fname}",
        })
    return out


def _resolve_report(filename):
    """把 URL 里的文件名解析成 outputs 内的真实路径，越界或不存在则 None。

    用白名单而不是黑名单：只接受不含路径分隔符的单个文件名的解析结果必须
    仍落在 OUTPUTS_DIR 内。黑名单（查 ".." 和分隔符）挡不住符号链接、以及
    Windows 上 "C:secret" 这类盘符相对路径。
    """
    if (not filename or filename != os.path.basename(filename)
            or not filename.startswith(("research_", "report_")) or not filename.endswith(".html")):
        return None
    filepath = os.path.realpath(os.path.join(OUTPUTS_DIR, filename))
    if os.path.dirname(filepath) != os.path.realpath(OUTPUTS_DIR):
        return None
    if not os.path.isfile(filepath):
        return None
    return filepath


def _list_artifacts(limit=None):
    """列出 outputs 下的 LaTeX 产物（PDF 优先，其次 .tex），并入报告列表。"""
    found = []
    for pattern in _ARTIFACT_GLOBS:
        found += glob.glob(os.path.join(OUTPUTS_DIR, pattern))
    paths = sorted(set(found), key=os.path.getmtime, reverse=True)
    out = []
    for fp in paths:
        rel = os.path.relpath(fp, OUTPUTS_DIR).replace("\\", "/")
        mtime = os.path.getmtime(fp)
        ext = os.path.splitext(fp)[1].lower()
        out.append({
            "filename": rel,
            "size_kb": round(os.path.getsize(fp) / 1024, 1),
            "mtime": mtime,
            "time_str": datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M"),
            "url": f"/reports/artifact/{rel}",
            "kind": "pdf" if ext == ".pdf" else "tex",
        })
    if limit is not None:
        out = out[:limit]
    return out


def _resolve_artifact(relpath):
    """把 URL 里的相对路径解析成 outputs 内的真实文件，越界或不存在则 None。

    与 _resolve_report 的单层白名单不同：LaTeX 产物在 latex_<ts>/ 子目录里，
    所以这里走 realpath + 包含检查——符号链接被 realpath 展开后再判断，
    任何逃出 OUTPUTS_DIR 的结果都拒绝。扩展名再限定一层。
    """
    if not relpath or "\\" in relpath:
        return None
    base = os.path.realpath(OUTPUTS_DIR)
    filepath = os.path.realpath(os.path.join(OUTPUTS_DIR, relpath))
    if filepath != base and not filepath.startswith(base + os.sep):
        return None
    if os.path.splitext(filepath)[1].lower() not in _ARTIFACT_EXT:
        return None
    if not os.path.isfile(filepath):
        return None
    return filepath


@report_bp.route("/reports")
def reports_page():
    """报告列表页"""
    reports = _list_reports(limit=_REPORT_LIMIT)
    return render_template("reports.html", reports=reports,
                           artifacts=_list_artifacts(limit=_REPORT_LIMIT))


@report_bp.route("/reports/view/<path:filename>")
def view_report(filename):
    """在线查看报告（新标签页打开）"""
    filepath = _resolve_report(filename)
    if not filepath:
        abort(404)
    resp = send_file(filepath, mimetype="text/html")
    resp.headers.update(_NO_CACHE)
    return resp


@report_bp.route("/reports/download/<path:filename>")
def download_report(filename):
    """下载报告"""
    filepath = _resolve_report(filename)
    if not filepath:
        abort(404)
    # download_name 会进 Content-Disposition 头；带引号/换行的文件名能让
    # 响应头被截断注入。send_file 自己会转义，但显式收敛到 basename 更稳。
    return send_file(filepath, as_attachment=True,
                     download_name=os.path.basename(filepath),
                     mimetype="text/html")


@report_bp.route("/api/reports")
def api_reports():
    """报告列表 API"""
    return jsonify(_list_reports(limit=_REPORT_LIMIT))


def _send_artifact(relpath, as_attachment):
    """按白名单 MIME 送出 LaTeX 产物；越界或类型不符直接 404。

    PDF 默认 inline（浏览器内置阅读器直接翻页），.tex 一律当附件下载。
    """
    filepath = _resolve_artifact(relpath)
    if not filepath:
        abort(404)
    ext = os.path.splitext(filepath)[1].lower()
    mimetype = _ARTIFACT_EXT[ext]
    if ext != ".pdf":
        as_attachment = True
    resp = send_file(filepath, as_attachment=as_attachment,
                     download_name=os.path.basename(filepath),
                     mimetype=mimetype)
    resp.headers.update(_NO_CACHE)
    return resp


@report_bp.route("/reports/artifact/<path:relpath>")
def view_artifact(relpath):
    """在线查看 LaTeX 产物（PDF 直接在浏览器里打开）"""
    return _send_artifact(relpath, as_attachment=False)


@report_bp.route("/reports/artifact/<path:relpath>/download")
def download_artifact(relpath):
    """下载 LaTeX 产物"""
    return _send_artifact(relpath, as_attachment=True)
