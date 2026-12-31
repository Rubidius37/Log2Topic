"""Self-contained playback of an already opened edition, with no dashboard state."""

from rewind_player import render_player


def theme(result):
    if any(s["kind"] == "streak" and s["evidence"]["days"] >= 14 for s in result["stories"]):
        return "pulse"
    return "prism" if result["topic_count"] >= 6 else "rewind"


def render(result, assets):
    music = (assets / (theme(result) + ".mp3")).read_bytes()
    return render_player(result, assets, product="Log2Topic", language=result["language"],
                         music=music, track=theme(result).title(), auto_language=result.get("auto_language", False))
