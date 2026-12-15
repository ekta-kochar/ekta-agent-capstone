"""Local SkillAlign AI workspace. Private documents stay in memory."""
import asyncio
import time
from src.agent.control import AnalysisJob, BusyError
import json
from html import escape

import streamlit as st

from src.prep_pdf import render_pdf
from src.app import WorkflowError, analyse, analyse_private, preview, samples
from src.agent.schemas import Documents
from src.documents import DocumentError, parse_cv, validate_text

st.set_page_config(page_title="SkillAlign AI", page_icon=":material/target:", layout="wide")
st.html("""
<style>
.stMainBlockContainer{max-width:1120px;padding-top:3.8rem;padding-bottom:3rem}
[data-testid="stVerticalBlockBorderWrapper"]{background:white}
[data-testid="stHeader"]{background:transparent}
[data-testid="stBaseButton-primary"]{min-height:3rem;font-weight:600}
.hero{position:relative;overflow:hidden;background:linear-gradient(112deg,#10253e,#123e50);
color:white;padding:27px 32px 30px;border-radius:20px}
.brand{display:flex;align-items:center;gap:10px;font-weight:650;font-size:17px}
.hero h1{color:white;font-size:clamp(26px,3.2vw,38px);letter-spacing:-1.2px;padding:18px 0 5px}
.hero .sub{color:#c3d7e3;font-size:15px}
.art{position:absolute;right:4%;top:50%;transform:translateY(-50%)}
.eyebrow{font-weight:700;letter-spacing:1.5px;font-size:11px;color:#567083;text-transform:uppercase}
.preview{border-left:3px solid #9bcdc7;background:#f5f9fa;padding:14px 17px;border-radius:0 10px 10px 0;
min-height:108px;line-height:1.55;color:#314b60;font-size:15px;white-space:pre-wrap}
.pill{display:inline-block;font-size:14px;font-weight:600;padding:5px 13px;margin:5px 5px 4px 0;
border-radius:20px;background:#dcf6ee;color:#09654e}
.gap{background:#fff0de;color:#904608}
.ring{width:154px;height:154px;border-radius:50%;display:grid;place-items:center;margin:4px auto}
.core{background:white;border-radius:50%;width:130px;height:130px;display:flex;flex-direction:column;
align-items:center;justify-content:center}
.score{font-size:30px;letter-spacing:-1px;font-weight:750;color:#14344a}
.quote{padding:11px 0;border-bottom:1px solid #e6ecf2;font-size:15px;color:#456076;overflow-wrap:anywhere}
.quote b{display:inline-block;min-width:90px;color:#153348}
@media(max-width:800px){.art{display:none}.hero{padding:20px}}
</style>
<div class="hero">
<div class="brand"><svg width="28" height="28" viewBox="0 0 28 28" fill="none">
<rect width="28" height="28" rx="8" fill="#7ee3cb"/>
<path d="M6 18l6-6 4 4 6-8M16 8h6v6" stroke="#103448" stroke-width="2.4" stroke-linejoin="round"/>
</svg>SkillAlign AI</div>
<h1>Skill gap analysis</h1>
<div class="sub">Compare your resume with a role and practise targeted interview questions.</div>
<svg class="art" width="225" height="210" viewBox="0 0 225 210" fill="none">
<g stroke="#7ce1ca" stroke-opacity=".24"><circle cx="112" cy="105" r="104"/>
<circle cx="112" cy="105" r="78"/><circle cx="112" cy="105" r="52"/>
<path d="M112 1v208M8 105h208M39 32l146 146M39 178L185 32"/></g>
<path d="M112 21L157 60L186 105L148 141L112 170L53 164L66 105L84 77Z"
stroke="#71e0c4" stroke-width="2" fill="#59c9b4" fill-opacity=".19"/>
<g fill="#a8f7dc"><circle cx="112" cy="21" r="4"/><circle cx="186" cy="105" r="4"/>
<circle cx="53" cy="164" r="4"/><circle cx="112" cy="170" r="4"/></g></svg></div>
""")

NAMES = {"resume_01": "Data Science", "resume_02": "Data Analysis",
         "jd_01": "Head of AI", "jd_02": "Python, SQL & Docker"}


def document(group, label, options, icon):
    with st.container(border=True):
        st.markdown(f":material/{icon}: **{label}**")
        choice = st.selectbox(label, options, key=group, label_visibility="collapsed",
                              format_func=lambda k: NAMES.get(k, k))
        return choice, st.empty()


def badges(title, skills, missing=False):
    pills = "".join(f'<span class="pill {"gap" if missing else ""}">{escape(s)}</span>'
                    for s in skills)
    st.html(f'<div class="eyebrow">{title} · {len(skills)}</div>{pills or "None"}')


def show_metrics(metrics):
    with st.expander("Local workflow metrics"):
        for stage, values in metrics.items():
            if not values.get("started", True):
                st.text(f"{stage} · Not started")
                continue
            usage = "tokens" if values.get("usage_complete", True) else "recorded tokens (incomplete)"
            st.text(f"{stage} · {values['seconds']:.2f}s · {values['calls']} calls · "
                    f"{values['retries']} retries · {values['tokens']} {usage} · "
                    f"{values['truncations']} truncated")


def show_results(result, docs):
    state = result.state
    sheet = json.loads(result.sheet)
    for warning in sheet.get("warnings", []):
        st.warning(warning)
    gap = state["gap"]
    percent = sheet["gap"]["coverage_percentage"]
    tokens = f"{result.tokens:,} tokens" if result.tokens is not None else "Token usage unavailable"
    if sheet.get("usage_complete") is False:
        tokens = f"{sum(m['tokens'] for m in sheet['metrics'].values()):,} recorded tokens · incomplete usage"
    st.subheader("Your results")
    role = sheet.get("role", {})
    if role:
        st.text(" · ".join(filter(None, (role["title"], role["company"]))))
    st.caption(f"{result.seconds:.2f} seconds  ·  {tokens}")
    st.caption("Coverage reflects explicit skills identified in the documents. Check evidence for omissions.")
    st.caption(f"{gap.matched_count} of {gap.required_count} JD skills matched")
    if percent is None:
        st.info("Incomplete · Score withheld" if sheet.get("provisional") else "N/A · No scorable skills identified.")
    else:
        with st.container(border=True):
            left, right = st.columns([1, 2], vertical_alignment="center")
            with left:
                st.html(f'<div class="ring" style="background:conic-gradient(#0c897a {percent}%,'
                        f'#e7eef3 0)"><div class="core"><div class="score">{percent:g}%</div>'
                        '<div class="eyebrow">Coverage</div></div></div>')
            with right:
                badges("Matched", gap.matched_skills)
                badges("Not evidenced in CV", gap.missing_skills, True)
    pdf, raw = st.columns(2)
    pdf.download_button("Download PDF", render_pdf(result.sheet),
                        file_name=state["filename"].replace(".json", ".pdf"),
                        mime="application/pdf", icon=":material/download:", on_click="ignore",
                        type="primary", width="stretch")
    raw.download_button("Download JSON", result.sheet, file_name=state["filename"],
                        mime="application/json", icon=":material/data_object:", on_click="ignore",
                        width="stretch")
    if sheet.get("metrics"):
        show_metrics(sheet["metrics"])
    if sheet.get("matched_evidence"):
        with st.container(border=True):
            st.markdown("#### Matched skill evidence")
            evidence = sheet["matched_evidence"]
            for quote in dict.fromkeys(e["evidence"] for e in evidence):
                labels = ", ".join(e["skill"] for e in evidence if e["evidence"] == quote)
                st.html(f'<div class="quote"><b>{escape(labels)}</b><br>{escape(quote)}</div>')
    if sheet.get("suggestions"):
        st.subheader("Interview practice")
        skills = list(sheet["suggestions"])
        for tab, skill in zip(st.tabs([escape(k).replace("[", "［") for k in skills]), skills):
            with tab:
                task = escape(sheet["suggestions"][skill])
                st.html(f'<div class="preview" style="min-height:0"><b>Practice task</b><br>{task}</div>')
                for q in state["questions"]:
                    if q.skill != skill:
                        continue
                    with st.container(border=True):
                        st.html(f'<div class="eyebrow">{q.difficulty or "Experience"}</div>'
                                f'<b>{escape(q.question)}</b>')
                        with st.expander("Suggested answer points"):
                            st.html("<ul>" + "".join(f"<li>{escape(point)}</li>"
                                    for point in q.answer_points) + "</ul>")
    with st.expander("Skill evidence", icon=":material/format_quote:"):
        for col, field, title in zip(st.columns(2), ("resume", "jd"), ("Resume", "Job description")):
            with col:
                st.markdown(f"**{title}**")
                for item in getattr(state["extraction"], field):
                    text = getattr(docs, field)
                    line = next((s for s in text.splitlines() if item.evidence in s), item.evidence)
                    st.html(f'<div class="quote"><b>{escape(item.skill)}</b>'
                            f'{escape(line).replace(escape(item.evidence), "<mark>"+escape(item.evidence)+"</mark>", 1)}</div>')


def reset_result():
    job = st.session_state.pop("job", None)
    if job:
        job.cancel()
    st.session_state.pop("result", None)


def clear_inputs():
    reset_result()
    for key in ("docs", "pair", "cv_text", "company", "title", "job_text"):
        st.session_state.pop(key, None)
    st.session_state.upload_id = st.session_state.get("upload_id", 0) + 1


def personal_form():
    first, second = st.columns(2)
    company = first.text_input("Company (optional)", key="company", max_chars=120,
                               on_change=reset_result, placeholder="Company name")
    title = second.text_input("Job title (optional)", key="title", max_chars=120,
                              on_change=reset_result, placeholder="Role you’re applying for")
    left, right = st.columns(2)
    cv = ""
    with left:
        st.markdown("**Your CV**")
        source = st.radio("CV source", ["Upload a file", "Paste text"], horizontal=True,
                          label_visibility="collapsed", on_change=reset_result)
        if source == "Upload a file":
            upload = st.file_uploader("Upload CV", type=["pdf", "docx", "txt"],
                                      key=f"file_{st.session_state.get('upload_id', 0)}",
                                      max_upload_size=5, on_change=reset_result)
            st.caption("Text-based PDF, DOCX or UTF-8 TXT. Scanned pages need OCR first.")
        else:
            cv = st.text_area("Paste your CV", key="cv_text", height=275,
                              on_change=reset_result, placeholder="Paste your complete CV here…")
    with right:
        jd_text = st.text_area("Job description", key="job_text", height=350,
                               on_change=reset_result, placeholder="Paste the full job description, including requirements…")
    st.caption("Local processing only · Cloud tracing off · No personal files saved by SkillAlign")
    clear, action = st.columns([2, 1])
    clear.button("Clear personal data", on_click=clear_inputs, icon=":material/delete:")
    start = action.button("Analyse Skills", type="primary", icon=":material/analytics:", width="stretch", disabled="job" in st.session_state)
    try:
        if source == "Upload a file" and upload is not None:
            cv = parse_cv(upload.name, upload.getvalue())
        if cv or start:
            cv = validate_text(cv)
        if jd_text or start:
            jd_text = validate_text(jd_text, "Job description")
        if cv or jd_text:
            with st.expander("Full document previews"):
                for label, text in (("CV", cv), ("Job description", jd_text)):
                    st.markdown(f"**{label} · {len(text.split()):,} words**")
                    st.text(text or "No text yet")
        if not (cv and jd_text):
            st.stop()
        return Documents(resume=cv, jd=jd_text), title, company, start
    except DocumentError as exc:
        reset_result()
        st.error(str(exc))
        st.stop()


mode = st.radio("Workspace", ["Analyse My CV", "Try a Demo"], horizontal=True,
                label_visibility="collapsed", on_change=clear_inputs)
private = mode == "Analyse My CV"
if private:
    docs, title, company, start = personal_form()
else:
    options = samples()
    left, right = st.columns(2)
    with left:
        resume, rbox = document("resume", "Resume", list(options["resumes"]), "description")
    with right:
        jd, jbox = document("jd", "Job description", list(options["job_descriptions"]), "work")
    pair = (resume, jd)
    if st.session_state.get("pair") != pair:
        reset_result()
        try:
            st.session_state.docs = asyncio.run(preview(*pair))
        except Exception:
            st.error("Sample unavailable. Check the manifest and local MCP installation.")
            st.stop()
        st.session_state.pair = pair
    docs = st.session_state.docs
    for box, text in [(rbox, docs.resume), (jbox, docs.jd)]:
        box.html(f'<div class="preview">{escape(text)}</div>')

    settings, action = st.columns([2, 1], vertical_alignment="center")
    with settings:
        tracing = st.toggle("Langfuse Cloud tracing", help="Send masked workflow data to your Langfuse project.")
        st.caption("Approved samples only  ·  Local inference with Ollama")
    with action:
        start = st.button("Analyse Skills", type="primary", icon=":material/analytics:", width="stretch", disabled="job" in st.session_state)
if start and "job" not in st.session_state:
    previous = st.session_state.get("result")
    if private and previous and not json.loads(previous.sheet).get("partial"):
        st.info("These inputs have already been analysed. Showing the existing result.")
    else:
        st.session_state.pop("result", None)
        if private:
            def operation(control, documents=docs, employer=company, role=title):
                return analyse_private(documents, company=employer, title=role, control=control)
        else:
            def operation(control, selection=pair, trace=tracing):
                return analyse(*selection, tracing=trace, control=control)
        st.session_state.job = AnalysisJob(operation)

if "job" in st.session_state:
    job = st.session_state.job
    panel = st.empty()
    with panel.container():
        live = st.status("Starting local analysis", expanded=True)
        cancel = st.button("Cancel analysis", on_click=job.cancel, disabled=job.control.cancel.is_set())
    # Streamlit yields on each update. Reruns reconnect to the session's single worker.
    while not job.result.done():
        control = job.control
        stage = "Stopping analysis" if control.stopped() else control.stage
        live.update(label=f"{stage} · {control.elapsed:.0f}s · {control.calls} model calls")
        time.sleep(0.25)
    panel.empty()
    st.session_state.pop("job", None)
    try:
        st.session_state.result = job.result.result()
    except (BusyError, WorkflowError) as exc:
        st.error(str(exc))
    except TimeoutError:
        st.warning("Analysis timed out. No verified report is available.")
        if job.control.metrics:
            show_metrics(job.control.metrics.snapshot(job.control))
    except Exception:
        st.error("Analysis unavailable. Check Ollama and the local MCP servers.")
if "result" in st.session_state:
    show_results(st.session_state.result, docs)
