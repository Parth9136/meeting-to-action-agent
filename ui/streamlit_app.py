"""Human-in-the-loop review UI. Run with: streamlit run ui/streamlit_app.py"""

import time
from pathlib import Path

import requests
import streamlit as st

st.set_page_config(page_title="Meeting-to-Action Agent", page_icon="🎬", layout="wide")

API = st.sidebar.text_input("Backend URL", value="http://localhost:8000")
st.title("🎬 Meeting-to-Action Agent")
st.caption("Upload a recording → review extracted actions with evidence → approve → notify the team.")


def api(method: str, path: str, **kwargs):
    response = requests.request(method, API + path, timeout=180, **kwargs)
    response.raise_for_status()
    return response.json()


# --------------------------- Input ---------------------------
mode = st.radio("Input type", ["Paste transcript", "Upload recording"], horizontal=True)
meeting_id = st.session_state.get("meeting_id")

if mode == "Paste transcript":
    with st.form("transcript_form"):
        title = st.text_input("Meeting title", value="Sprint planning")
        transcript = st.text_area(
            "Transcript (include timestamps like [12.3s] for best results)",
            height=180,
            value=(
                "[12.0s] Sarah: I'll send the revised budget to the client by Friday.\n"
                "[15.0s] John: Let's go with option B then.\n"
                "[20.0s] Sarah: I have completed the API integration that was assigned to me.\n"
                "[25.0s] John: Can someone book the venue? I'm blocked on the guest list."
            ),
        )
        if st.form_submit_button("Analyze meeting"):
            data = api(
                "POST",
                "/api/meetings/transcript",
                json={"title": title, "text": transcript},
            )
            st.session_state.meeting_id = data["id"]
            meeting_id = data["id"]
            st.success(f"Meeting queued: {data['id']}")
else:
    with st.form("upload_form"):
        title = st.text_input("Meeting title", value="Uploaded meeting")
        uploaded = st.file_uploader(
            "Audio or video file", type=["mp4", "mov", "webm", "mkv", "mp3", "wav", "m4a"]
        )
        if st.form_submit_button("Upload & analyze"):
            if uploaded is None:
                st.warning("Choose a file first.")
            else:
                data = api(
                    "POST",
                    "/api/meetings/upload",
                    files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type)},
                )
                st.session_state.meeting_id = data["id"]
                meeting_id = data["id"]
                st.success(f"Uploaded: {data['id']}")

# --------------------------- Poll + review ---------------------------
if meeting_id:
    st.divider()
    placeholder = st.empty()
    meeting = None
    for _ in range(90):
        meeting = api("GET", f"/api/meetings/{meeting_id}")
        if meeting["status"] != "queued":
            break
        placeholder.info("Agent is working… transcribing → perceiving → extracting → resolving")
        time.sleep(1)
    placeholder.empty()

    if meeting is None:
        st.error("Could not load meeting.")
        st.stop()

    if meeting["status"] == "error":
        st.error(f"Pipeline failed: {meeting.get('error')}")
    elif meeting["status"] == "review":
        st.subheader(meeting["title"])
        st.markdown("**Summary**")
        st.write(meeting["summary"] or "_No summary_")

        if meeting["participants"]:
            st.caption("Participants: " + ", ".join(meeting["participants"]))

        items = meeting["items"]
        actions = [i for i in items if i["kind"] == "action"]
        decisions = [i for i in items if i["kind"] == "decision"]
        questions = [i for i in items if i["kind"] == "question"]

        tab_actions, tab_decisions, tab_questions = st.tabs(
            [f"Actions ({len(actions)})", f"Decisions ({len(decisions)})", f"Open questions ({len(questions)})"]
        )

        def render_item(item: dict) -> None:
            badge = {
                "proposed": "🟡 proposed",
                "approved": "🟢 approved",
                "rejected": "🔴 rejected",
            }.get(item["status"], item["status"])
            with st.container(border=True):
                left, right = st.columns([5, 1])
                with left:
                    st.markdown(f"**{item['text']}**")
                    st.caption(
                        f"Owner: {item['owner'] or 'Unassigned'} · "
                        f"Due: {item['due_date'] or '—'} · "
                        f"Confidence: {item['confidence']:.2f} · {badge}"
                    )
                    if item["jira_key"]:
                        st.caption(f"Jira: {item['jira_key']}")
                    st.write(f"> {item['source_quote']}")
                    if item["notes"]:
                        st.info(item["notes"])
                    if item.get("frame_path") and Path(item["frame_path"]).exists():
                        st.image(item["frame_path"], caption="Screen evidence", width=360)
                with right:
                    if item["status"] == "proposed":
                        if st.button("✅ Approve", key=f"ap_{item['id']}"):
                            api("POST", f"/api/items/{item['id']}/approve")
                            st.rerun()
                        if st.button("❌ Reject", key=f"rj_{item['id']}"):
                            api("POST", f"/api/items/{item['id']}/reject")
                            st.rerun()
                    else:
                        st.write("—")
                with st.expander("Edit before approving"):
                    new_text = st.text_input("Task", item["text"], key=f"tx_{item['id']}")
                    new_owner = st.text_input("Owner", item["owner"] or "", key=f"ow_{item['id']}")
                    new_due = st.text_input("Due date", item["due_date"] or "", key=f"du_{item['id']}")
                    if st.button("Save changes", key=f"sv_{item['id']}"):
                        api(
                            "POST",
                            f"/api/items/{item['id']}/update",
                            json={"text": new_text, "owner": new_owner, "due_date": new_due},
                        )
                        st.rerun()

        with tab_actions:
            for item in actions:
                render_item(item)
        with tab_decisions:
            for item in decisions:
                render_item(item)
        with tab_questions:
            for item in questions:
                render_item(item)

        st.divider()
        st.subheader("Finalize")
        channel = st.selectbox("Send recap via", ["slack", "email", "both"])
        recipients = st.text_input("Email recipients (comma separated, only for email/both)")
        if st.button("Send recap & finish"):
            result = api(
                "POST",
                f"/api/meetings/{meeting_id}/finalize",
                json={
                    "channel": channel,
                    "recipients": [x.strip() for x in recipients.split(",") if x.strip()],
                },
            )
            st.success(f"Done! Recap sent via {result['channel']}.")

        with st.expander("Transcript"):
            st.text(meeting["transcript"])
        with st.expander("Agent trace"):
            for event in api("GET", f"/api/meetings/{meeting_id}/events"):
                st.caption(f"[{event['step']}] {event['message']}")
