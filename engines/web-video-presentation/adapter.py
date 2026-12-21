"""web-video-presentation 引擎：把分镜渲染成自包含 HTML 演示页，再用 Chromium 录制成 MP4。

  python engines/web-video-presentation/adapter.py check   --workdir <wd>
  python engines/web-video-presentation/adapter.py plan    --workdir <wd>
  python engines/web-video-presentation/adapter.py build   --workdir <wd>
  python engines/web-video-presentation/adapter.py preview --workdir <wd>
  python engines/web-video-presentation/adapter.py render  --workdir <wd>
  python engines/web-video-presentation/adapter.py qc      --workdir <wd>

依赖：node 不需要；需要 edge-tts（配音）、ffmpeg、Chromium（CDP 截图）。
"""
import argparse
import asyncio
import base64
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import urllib.request
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1].parent / "scripts"))
from base import Adapter, run_adapter  # noqa: E402
import _cli  # noqa: E402
from _util import read_json, write_json  # noqa: E402

FPS = 12
VOICE_CPJ = ("zh-CN-YunxiNeural", "+12%")
VOICE_FXB = ("zh-CN-YunyangNeural", "+4%")
SAMPLE_RATE = 24000


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def find_chrome():
    env = os.environ.get("KIVI_CHROME")
    if env and Path(env).is_file():
        return env
    local = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
    cands = []
    if local.is_dir():
        cands += sorted(local.glob("chromium-*/chrome-win64/chrome.exe"))
        cands += sorted(local.glob("chromium-*/chrome-win/chrome.exe"))
    cands += [
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
        Path("C:/Program Files/Microsoft/Edge/Application/msedge.exe"),
    ]
    for c in cands:
        if c.is_file():
            return str(c)
    return None


def _kind(template_id):
    if "chanpinjun" in (template_id or ""):
        return "cpj"
    if "ai-fengxiangbiao" in (template_id or ""):
        return "fxb"
    return "cpj"


def _data_uri(path):
    if not path or not Path(path).is_file():
        return ""
    ext = Path(path).suffix.lower().lstrip(".") or "png"
    mime = "jpeg" if ext in ("jpg", "jpeg") else ext
    return "data:image/%s;base64,%s" % (mime, base64.b64encode(Path(path).read_bytes()).decode("ascii"))


async def _tts_async(text, voice, rate, mp3_path):
    import edge_tts
    last = None
    for _ in range(3):
        try:
            c = edge_tts.Communicate(text, voice, rate=rate)
            await c.save(str(mp3_path))
            if mp3_path.is_file() and mp3_path.stat().st_size > 1000:
                return
        except Exception as e:  # noqa: BLE001
            last = e
            await asyncio.sleep(0.6)
    raise RuntimeError("edge-tts 合成失败：%s（%s）" % (last, text[:20]))


def _to_wav(ffmpeg, mp3_path, wav_path):
    r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(mp3_path),
                        "-ac", "1", "-ar", str(SAMPLE_RATE), "-sample_fmt", "s16", str(wav_path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not wav_path.is_file():
        raise RuntimeError("ffmpeg 转 wav 失败：%s" % (r.stderr or "")[:200])


def _wav_duration(wav_path):
    with wave.open(str(wav_path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def _wav_frames(wav_path):
    with wave.open(str(wav_path), "rb") as w:
        return w.readframes(w.getnframes())


def _load_template(wd):
    st = read_json(wd / "design" / "style-template.json", {}) or {}
    brand_dir = Path((st.get("brand") or {}).get("dir", ""))
    meta = read_json(wd / "meta.json", {}) or {}
    if not brand_dir.is_dir() and meta.get("brand"):
        cand = Path(meta["brand"])
        brand_dir = cand if cand.is_dir() else Path.home() / ".kivi-media" / "brands" / meta["brand"]
    return st, brand_dir


def _prepare_audio(wd, storyboard, kind, ffmpeg):
    pkg = wd / "package"
    tts_dir = pkg / "tts"
    tts_dir.mkdir(parents=True, exist_ok=True)
    voice, rate = VOICE_CPJ if kind == "cpj" else VOICE_FXB
    scenes = storyboard.get("scenes") or []
    lead = 0.15
    timeline = []
    cursor = lead
    for i, sc in enumerate(scenes):
        text = ((sc.get("content") or {}).get("narration") or "").strip()
        if not text:
            dur = 2.0
            wav_path = None
        else:
            key = hashlib.sha1(("%s|%s|%s" % (voice, rate, text)).encode("utf-8")).hexdigest()[:16]
            mp3 = tts_dir / (key + ".mp3")
            wav_path = tts_dir / (key + ".wav")
            if not wav_path.is_file():
                if not mp3.is_file():
                    asyncio.run(_tts_async(text, voice, rate, mp3))
                _to_wav(ffmpeg, mp3, wav_path)
            dur = _wav_duration(wav_path)
        gap = 0.9 if i == len(scenes) - 1 else 0.32
        total = max(1.8, round(dur + gap, 2))
        timeline.append({"id": sc.get("id"), "start": round(cursor, 2), "duration": total,
                         "audio_duration": round(dur, 2), "wav": str(wav_path) if wav_path else ""})
        cursor += total
    # 合成整条音频
    out_wav = pkg / "audio.wav"
    with wave.open(str(out_wav), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(b"\x00\x00" * int(SAMPLE_RATE * lead))
        for i, item in enumerate(timeline):
            if item["wav"] and Path(item["wav"]).is_file():
                out.writeframes(_wav_frames(item["wav"]))
            pad = item["duration"] - item["audio_duration"]
            if pad > 0:
                out.writeframes(b"\x00\x00" * int(SAMPLE_RATE * pad))
    return timeline, round(cursor, 2), str(out_wav)


DECK_JS = r"""
const D = window.DECK;
const stage = document.getElementById('stage');
stage.style.width = D.width + 'px';
stage.style.height = D.height + 'px';
function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];}); }
function cl(v){ return Math.min(1, Math.max(0, v)); }
function visual(kind, accent, accent2){
  var k = kind || 'news';
  if(k === 'bars'){
    return '<div class="mock"><div class="mock-k">OUTPUT TOKEN</div><div class="bars">'+
      '<i style="height:78%"></i><i style="height:64%"></i><i style="height:52%"></i><i style="height:40%"></i><i style="height:30%;background:'+accent+'"></i><i style="height:22%;background:'+accent+'"></i>'+
      '</div><div class="mock-big" style="color:'+accent+'">-40%</div><div class="mock-f">Gemini Helium · default thinking</div></div>';
  }
  if(k === 'chat'){
    return '<div class="mock mock-call"><div class="call-top"><span class="dot-live"></span> GPT-Live-1.2 · 全双工视频</div>'+
      '<div class="call-grid"><div class="call-tile">你</div><div class="call-tile" style="border-color:'+accent+'">AI</div></div>'+
      '<div class="call-wave"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>'+
      '<div class="mock-f">听 · 说 · 看 同时进行</div></div>';
  }
  if(k === 'chip'){
    return '<div class="mock mock-chip"><div class="chip-box"><div class="chip-core" style="background:linear-gradient(135deg,'+accent+','+accent2+')">30B</div>'+
      '<div class="pins"></div></div><div class="mock-k">OPEN WEIGHTS · APACHE 2.0</div><div class="mock-big">1× GPU</div><div class="mock-f">Muse Glimmer 1.5 · 单卡本地运行</div></div>';
  }
  if(k === 'math'){
    return '<div class="mock mock-math"><div class="mock-k">MULTI-AGENT PROOF</div>'+
      '<div class="nodes"><span style="border-color:'+accent+'">数论</span><span style="border-color:'+accent2+'">博弈论</span><span>理论 CS</span><span style="border-color:'+accent+'">Cogentic</span></div>'+
      '<div class="formula">∃ p ∈ ℙ &nbsp;·&nbsp; Σ proof ✓</div><div class="mock-f">Gemini 4 Argon / Carbon / Neon</div></div>';
  }
  if(k === 'shield'){
    return '<div class="mock mock-shield"><div class="shield" style="border-color:'+accent+'"><span style="color:'+accent+'">✓</span></div>'+
      '<div class="mock-k">FORMAL VERIFICATION</div><div class="mock-big">SIGNAL</div><div class="mock-f">AlphaProof Code · 机器码级验证</div></div>';
  }
  if(k === 'blender'){
    return '<div class="mock mock-blender"><div class="wire"><div class="roof"></div><div class="col"></div><div class="col c2"></div><div class="col c3"></div></div>'+
      '<div class="mem"><div class="mem-bar"><i style="width:100%"></i></div><div class="mem-lab">33GB <b style="color:'+accent+'">→ 2GB</b></div></div><div class="mock-f">GPT-6.3 Astra × Blender · 圆明园复原</div></div>';
  }
  return '<div class="mock mock-news"><div class="mock-k">AI DAILY · 2026-12-19</div><div class="news-lines"><i></i><i></i><i></i><i style="width:62%"></i></div><div class="mock-f">12 件大事 · 10 个来源</div></div>';
}
function cpjSubtitle(sc){
  if(!sc.caption) return '';
  if(D.version === 'v0'){
    return '<div class="cpj-sub-v0">'+esc(sc.caption)+'</div>';
  }
  return '<div class="cpj-sub-v1"><span>'+esc(sc.caption)+'</span></div>';
}
function renderCpj(sc, p, t){
  var c = sc.content || {};
  var accent = D.tokens.accent, accent2 = D.tokens.accent2;
  var h = '<div class="cpj-root">';
  if(sc.type === 'title'){
    h += '<div class="cpj-bg" style="background:radial-gradient(circle at 76% 28%,'+accent2+'66,transparent 52%),linear-gradient(135deg,#0B1220,#12233F 62%,#0B1220)"></div>';
    h += '<div class="cpj-hook" style="opacity:'+cl(p*5)+';transform:translateY('+((1-cl(p*4))*34)+'px)">';
    h += '<div class="cpj-badge-big">'+esc(c.kicker || '一周 AI 大事')+'</div>';
    h += '<div class="cpj-hook-title">'+esc(c.text || '')+'</div>';
    h += '<div class="cpj-hook-sub">'+esc(c.sub || '')+'</div>';
    h += '<div class="cpj-hook-meta">'+esc(c.meta || '')+'</div></div>';
  } else if(sc.type === 'cta'){
    h += '<div class="cpj-bg" style="background:linear-gradient(135deg,#0B1220,#12233F)"></div>';
    h += '<div class="cpj-end"><img src="'+D.logo+'" class="cpj-end-logo"><div class="cpj-end-t">'+esc(c.text || '')+'</div><div class="cpj-end-s">'+esc(c.sub || '')+'</div></div>';
  } else {
    h += '<div class="cpj-bg" style="background:linear-gradient(135deg,'+(c.bg1 || '#0E1A2B')+','+(c.bg2 || '#132B4A')+')"></div>';
    h += '<div class="cpj-zoom" style="transform:scale('+(1 + 0.035*p)+')">';
    h += '<div class="cpj-left">';
    h += '<div class="cpj-kicker"><span>'+esc(c.kicker || '')+'</span></div>';
    h += '<div class="cpj-title" style="opacity:'+cl(p*5)+';transform:translateY('+((1-cl(p*4))*26)+'px)">'+esc(c.title || '')+'</div>';
    if(c.sub) h += '<div class="cpj-sub">'+esc(c.sub)+'</div>';
    h += '<div class="cpj-points">';
    (c.points || []).forEach(function(pt, i){
      var ap = cl((p - i*0.1) * 5);
      h += '<div class="cpj-point" style="opacity:'+ap+';transform:translateX('+((1-ap)*26)+'px)"><i style="background:'+accent+'"></i><span>'+esc(pt)+'</span></div>';
    });
    h += '</div></div>';
    h += '<div class="cpj-right" style="opacity:'+cl(p*4+0.25)+';transform:translateY('+((1-cl(p*3))*22)+'px)">'+visual(c.visual, accent, accent2)+'</div>';
    h += '</div>';
    h += '<div class="cpj-source">'+esc(c.source || '')+'</div>';
  }
  h += cpjSubtitle(sc);
  if(D.version === 'v0'){
    var chName = D.chapterNames[sc.chapter] || '';
    h += '<div class="cpj-progress"><i style="width:'+((D.sceneIndex[sc.id]/D.scenes.length + p/D.scenes.length)*100)+'%"></i></div>';
    h += '<div class="cpj-chap">'+esc(chName)+'</div>';
  } else {
    if(sc.type === 'title' && t < 2.0) h += '<div class="cpj-open-badge">一周 AI 大事</div>';
    h += '<div class="cpj-wm"><img src="'+D.logoLight+'"><span>LazyCat × Kivi</span></div>';
  }
  h += '</div>';
  stage.innerHTML = h;
}
function fxbCaption(sc){ return sc.caption ? '<div class="fxb-caption">'+esc(sc.caption)+'</div>' : ''; }
function renderFxb(sc, p, t){
  var c = sc.content || {};
  var accent = D.tokens.accent, accent2 = D.tokens.accent2;
  var isV0 = D.version === 'v0';
  var win = isV0 ? {t:0.06, l:0.05, w:0.90, h:0.54} : {t:0.155, l:0.06, w:0.87, h:0.545};
  var h = '<div class="fxb-root">';
  if(sc.type === 'cta'){
    h += '<div class="fxb-end"><img src="'+D.logoDark+'" class="fxb-end-logo"><div class="fxb-end-t">'+esc(c.text || '点赞 关注 收藏')+'</div><div class="fxb-end-s">'+esc(c.sub || 'LazyCat × Kivi · 下期见')+'</div></div></div>';
    stage.innerHTML = h;
    return;
  }
  h += '<div class="fxb-window" style="left:'+(win.l*100)+'%;top:'+(win.t*100)+'%;width:'+(win.w*100)+'%;height:'+(win.h*100)+'%">';
  h += '<div class="fxb-bar"><div class="fxb-bar-l"><img src="'+D.logoLight+'"><span>LazyCat 观察</span></div><div class="fxb-dots"><i class="r"></i><i class="y"></i><i class="g"></i></div></div>';
  h += '<div class="fxb-body">';
  if(sc.type === 'title'){
    h += '<div class="fxb-intro"><div class="fxb-intro-k">'+esc(c.kicker || 'AI DAILY · 2026-12-19')+'</div><div class="fxb-intro-t">'+esc(c.text || '')+'</div><div class="fxb-intro-s">'+esc(c.sub || '')+'</div></div>';
  } else {
    h += visual(c.visual, accent, accent2);
  }
  h += '</div>';
  if(D.version === 'v1' && sc.type === 'custom'){
    h += '<div class="fxb-hl" style="width:'+(18 + 42*cl(p*1.4))+'%"></div>';
    if(c.visual === 'bars' || c.visual === 'math') h += '<div class="fxb-redbox"></div>';
  }
  h += fxbCaption(sc) + '</div>';
  var ttop = isV0 ? 0.62 : 0.70;
  var tpos = isV0 ? 'left:6%;right:6%;text-align:center' : 'left:6%;text-align:left';
  h += '<div class="fxb-title" style="top:'+(ttop*100)+'%;'+tpos+'"><div class="l1" style="color:'+accent+'">一周AI大事</div><div class="l2">AI 闯入高并发工作流</div></div>';
  h += '<div class="fxb-wm"><img src="'+D.logoDark+'"><span>LazyCat × Kivi</span></div>';
  h += '</div>';
  stage.innerHTML = h;
}
window.__seek = function(t){
  var scenes = D.scenes, idx = 0;
  for(var i=0;i<scenes.length;i++){ if(t >= scenes[i].start) idx = i; }
  var sc = scenes[idx] || scenes[scenes.length-1];
  var p = sc.duration > 0 ? (t - sc.start) / sc.duration : 0;
  if(D.kind === 'cpj') renderCpj(sc, p, t); else renderFxb(sc, p, t);
};
window.__seek(0);
window.__ready = true;
"""

HTML_CSS = r"""
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:100%;height:100%;background:#000;overflow:hidden;font-family:'Microsoft YaHei','Noto Sans SC',sans-serif}
#stage{position:absolute;left:0;top:0;overflow:hidden;background:#000}
.cpj-root,.fxb-root{position:absolute;inset:0;overflow:hidden}
.cpj-bg{position:absolute;inset:0}
.cpj-zoom{position:absolute;inset:0;display:flex;align-items:center;padding:0 7% 0 6%;gap:4%}
.cpj-left{width:54%;position:relative;z-index:2}
.cpj-right{width:42%;position:relative;z-index:2}
.cpj-kicker span{display:inline-block;background:rgba(255,255,255,.12);color:#fff;border-radius:999px;padding:10px 24px;font-size:24px;font-weight:700;letter-spacing:1px}
.cpj-title{font-size:78px;line-height:1.08;font-weight:900;color:#fff;margin-top:26px;letter-spacing:-1px}
.cpj-sub{font-size:34px;color:rgba(255,255,255,.86);margin-top:18px;font-weight:600}
.cpj-points{margin-top:34px;display:flex;flex-direction:column;gap:18px}
.cpj-point{display:flex;align-items:center;gap:16px;font-size:30px;color:#EAF2FF;font-weight:600}
.cpj-point i{display:inline-block;width:14px;height:14px;border-radius:4px;flex:none}
.cpj-source{position:absolute;left:6%;bottom:15%;font-size:20px;color:rgba(255,255,255,.55);z-index:2}
.cpj-sub-v0{position:absolute;left:0;right:0;bottom:4%;text-align:center;z-index:5;font-size:38px;font-weight:900;color:#fff;-webkit-text-stroke:6px #000;paint-order:stroke fill;text-shadow:0 3px 10px rgba(0,0,0,.8)}
.cpj-sub-v1{position:absolute;left:0;right:0;bottom:3.5%;display:flex;justify-content:center;z-index:5}
.cpj-sub-v1 span{background:#080808;color:#fff;font-size:36px;font-weight:800;padding:12px 34px;border-radius:16px;max-width:84%;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cpj-progress{position:absolute;left:0;top:0;right:0;height:8px;background:rgba(255,255,255,.14);z-index:6}
.cpj-progress i{display:block;height:100%;background:#2BD576}
.cpj-chap{position:absolute;left:3%;top:3.5%;background:rgba(0,0,0,.55);color:#fff;font-size:22px;font-weight:700;padding:8px 18px;border-radius:10px;z-index:6}
.cpj-pip{position:absolute;right:3%;top:3.5%;width:168px;background:#0B1220;border:2px solid rgba(255,255,255,.35);border-radius:16px;overflow:hidden;z-index:6}
.cpj-pip img{display:block;width:100%;height:95px;object-fit:cover}
.cpj-pip span{display:block;text-align:center;color:#fff;font-size:17px;padding:6px 0}
.cpj-open-badge{position:absolute;left:4%;top:5%;background:#2BD576;color:#06210F;font-size:26px;font-weight:900;padding:12px 26px;border-radius:14px;z-index:6}
.cpj-wm{position:absolute;right:3%;top:3.5%;display:flex;align-items:center;gap:10px;z-index:6}
.cpj-wm img{height:44px;display:block;opacity:.92}
.cpj-wm span{color:#fff;font-size:20px;font-weight:700;opacity:.75}
.cpj-hook{position:absolute;left:7%;top:22%;z-index:3}
.cpj-badge-big{display:inline-block;background:#2BD576;color:#06210F;font-size:34px;font-weight:900;padding:14px 34px;border-radius:16px}
.cpj-hook-title{font-size:128px;line-height:1.02;font-weight:900;color:#fff;margin-top:30px;letter-spacing:-2px}
.cpj-hook-sub{font-size:46px;color:rgba(255,255,255,.88);margin-top:22px;font-weight:700}
.cpj-hook-meta{font-size:28px;color:rgba(255,255,255,.55);margin-top:26px}
.cpj-end{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:26px}
.cpj-end-logo{height:120px}
.cpj-end-t{font-size:78px;color:#fff;font-weight:900}
.cpj-end-s{font-size:34px;color:rgba(255,255,255,.75);font-weight:600}
.mock{position:relative;background:rgba(255,255,255,.94);border-radius:26px;padding:34px;color:#0B1220;min-height:340px;box-shadow:0 24px 70px rgba(0,0,0,.35);overflow:hidden}
.mock-k{font-size:20px;font-weight:800;letter-spacing:2px;color:#5B6B82}
.mock-big{font-size:74px;font-weight:900;line-height:1.05;margin-top:10px}
.mock-f{margin-top:18px;font-size:20px;color:#4A5A70;font-weight:600}
.bars{display:flex;align-items:flex-end;gap:12px;height:150px;margin-top:24px}
.bars i{flex:1;background:#C7D6EA;border-radius:8px 8px 4px 4px;display:block}
.mock-call{background:linear-gradient(160deg,#101C2E,#1B3152);color:#fff;min-height:340px}
.call-top{font-size:22px;font-weight:800;display:flex;align-items:center;gap:10px}
.dot-live{width:12px;height:12px;border-radius:50%;background:#2BD576;display:inline-block}
.call-grid{display:flex;gap:16px;margin-top:22px}
.call-tile{flex:1;height:150px;border:2px solid rgba(255,255,255,.3);border-radius:18px;display:flex;align-items:center;justify-content:center;font-size:34px;font-weight:800;background:rgba(255,255,255,.06)}
.call-wave{display:flex;gap:8px;align-items:flex-end;height:44px;margin-top:20px}
.call-wave i{flex:1;background:#2BD576;border-radius:4px;display:block}
.call-wave i:nth-child(odd){height:60%}.call-wave i:nth-child(even){height:100%}
.mock-chip{text-align:center}
.chip-box{position:relative;width:170px;height:170px;margin:0 auto 16px}
.chip-core{width:150px;height:150px;margin:10px;border-radius:22px;color:#fff;font-size:48px;font-weight:900;display:flex;align-items:center;justify-content:center}
.mock-math .nodes{display:flex;flex-wrap:wrap;gap:12px;margin-top:18px}
.mock-math .nodes span{border:2px solid #C7D6EA;border-radius:12px;padding:10px 18px;font-size:22px;font-weight:800}
.formula{margin-top:20px;font-size:28px;font-weight:800;color:#12233F;font-family:Georgia,serif}
.mock-shield{text-align:center}
.shield{width:120px;height:140px;margin:0 auto 12px;border:8px solid #2BD576;border-radius:26px 26px 60px 60px;display:flex;align-items:center;justify-content:center;font-size:64px;font-weight:900;background:rgba(43,213,118,.08)}
.mock-blender{display:flex;align-items:center;gap:26px}
.wire{position:relative;width:150px;height:170px;border:3px solid #12233F;border-radius:8px;flex:none}
.wire .roof{position:absolute;left:14px;top:16px;width:118px;height:26px;border:3px solid #12233F;border-radius:50%}
.wire .col{position:absolute;left:26px;top:50px;width:16px;height:100px;background:#12233F}
.wire .col.c2{left:64px;top:42px;height:108px}
.wire .col.c3{left:102px;top:50px;height:100px}
.mem{flex:1}
.mem-bar{height:18px;background:#DCE6F2;border-radius:9px;overflow:hidden}
.mem-bar i{display:block;height:100%;background:#3B82F6;border-radius:9px}
.mem-lab{font-size:28px;font-weight:900;margin-top:12px}
.news-lines{display:flex;flex-direction:column;gap:16px;margin-top:26px}
.news-lines i{display:block;height:22px;background:#DCE6F2;border-radius:8px;width:92%}
.fxb-root{background:#070506;background-image:repeating-linear-gradient(0deg,rgba(255,255,255,.055) 0px,rgba(255,255,255,.055) 1px,transparent 1px,transparent 6px)}
.fxb-window{position:absolute;background:#fff;border-radius:26px;overflow:hidden;box-shadow:0 18px 50px rgba(0,0,0,.55);display:flex;flex-direction:column}
.fxb-bar{height:9%;min-height:52px;display:flex;align-items:center;justify-content:space-between;padding:0 22px;border-bottom:1px solid #E8EDF4;flex:none}
.fxb-bar-l{display:flex;align-items:center;gap:10px}
.fxb-bar-l img{height:30px;display:block}
.fxb-bar-l span{font-size:20px;font-weight:800;color:#0B1220}
.fxb-dots{display:flex;gap:7px}
.fxb-dots i{width:12px;height:12px;border-radius:50%;display:block}
.fxb-dots .r{background:#FF5F57}.fxb-dots .y{background:#FEBC2E}.fxb-dots .g{background:#28C840}
.fxb-body{flex:1;min-height:0;position:relative;background:#F7F9FC;overflow:hidden;display:flex;align-items:center;justify-content:center;padding:22px}
.fxb-body .mock{width:100%;min-height:0;box-shadow:none;background:#fff;border-radius:18px;padding:24px}
.fxb-body .mock-call{background:linear-gradient(160deg,#101C2E,#1B3152);color:#fff}
.fxb-body .mock-call .mock-f{color:rgba(255,255,255,.78)}
.fxb-body .mock-call .call-tile{border-color:rgba(255,255,255,.35)}
.fxb-body .mock-big{font-size:56px}
.fxb-intro{text-align:center;padding:20px}
.fxb-intro-k{font-size:20px;font-weight:800;letter-spacing:2px;color:#5B6B82}
.fxb-intro-t{font-size:52px;font-weight:900;color:#0B1220;margin-top:14px;line-height:1.15}
.fxb-intro-s{font-size:24px;color:#4A5A70;margin-top:14px;font-weight:600}
.fxb-caption{flex:none;background:#fff;border-top:1px solid #E8EDF4;text-align:center;font-size:25px;font-weight:800;color:#0B1220;padding:14px 16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fxb-hl{position:absolute;left:9%;top:24%;height:26px;background:rgba(43,213,118,.42);border-radius:6px;z-index:3}
.fxb-redbox{position:absolute;left:8%;top:18%;right:8%;bottom:20%;border:4px solid #F58A6E;border-radius:14px;z-index:4}
.fxb-title{position:absolute;z-index:5}
.fxb-title .l1{font-size:84px;font-weight:900;line-height:1.05;letter-spacing:-1px}
.fxb-title .l2{font-size:54px;font-weight:900;color:#fff;line-height:1.15;margin-top:6px}
.fxb-wm{position:absolute;right:5%;bottom:4.5%;display:flex;align-items:center;gap:8px;z-index:6}
.fxb-wm img{height:34px;display:block;opacity:.9}
.fxb-wm span{color:rgba(255,255,255,.7);font-size:17px;font-weight:700}
.fxb-end{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:26px;background:#070506}
.fxb-end-logo{height:110px}
.fxb-end-t{font-size:74px;font-weight:900;color:#fff}
.fxb-end-s{font-size:28px;color:rgba(255,255,255,.7);font-weight:600}
"""

HTML_HEAD = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>__TITLE__</title><style>__CSS__</style></head>
<body><div id="stage"></div><script>window.DECK=__DECK__;</script><script>__JS__</script></body></html>"""


def _build_html(wd, storyboard, timeline, total, template, brand_dir, kind):
    meta = storyboard.get("meta") or {}
    aspect = meta.get("aspect") or "16:9"
    width, height = (1280, 720) if aspect == "16:9" else (720, 1280)
    scenes = []
    chapter_names = {}
    for ch in storyboard.get("chapters") or []:
        chapter_names[ch.get("id")] = ch.get("name") or ""
    for sc, tm in zip(storyboard.get("scenes") or [], timeline):
        item = {
            "id": sc.get("id"), "chapter": sc.get("chapter"), "type": sc.get("type"),
            "content": sc.get("content") or {}, "caption": (sc.get("content") or {}).get("caption", ""),
            "start": tm["start"], "duration": tm["duration"],
        }
        scenes.append(item)
    logo_dark = _data_uri(brand_dir / "logo_on_dark.png") or _data_uri(brand_dir / "logo_on_light.png")
    logo_light = _data_uri(brand_dir / "logo_on_light.png") or logo_dark
    presenter = _data_uri(brand_dir / "presenter.png") or _data_uri(brand_dir / "avatar" / "image.png")
    brand = template.get("brand") or {}
    tokens = brand.get("tokens") or {"accent": "#2BD576", "accent2": "#3B82F6", "ink": "#0B1220"}
    deck = {
        "title": meta.get("title") or "",
        "width": width, "height": height, "fps": FPS,
        "kind": kind,
        "version": template.get("template_version") or "v0",
        "templateId": template.get("template_id") or "",
        "tokens": tokens,
        "logo": logo_dark, "logoDark": logo_dark, "logoLight": logo_light, "presenter": presenter,
        "chapterNames": chapter_names,
        "sceneIndex": {s["id"]: i for i, s in enumerate(scenes)},
        "scenes": scenes, "total": total,
    }
    html = (HTML_HEAD.replace("__TITLE__", deck["title"])
            .replace("__CSS__", HTML_CSS)
            .replace("__DECK__", json.dumps(deck, ensure_ascii=False))
            .replace("__JS__", DECK_JS))
    out = wd / "package" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out, deck


async def _shoot(html_path, out_dir, width, height, times, prefix="f"):
    import aiohttp
    chrome = find_chrome()
    if not chrome:
        raise RuntimeError("找不到 Chromium，可设置环境变量 KIVI_CHROME")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    tmpdir = tempfile.mkdtemp(prefix="kivi-chrome-")
    proc = subprocess.Popen([
        chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
        "--no-default-browser-check", "--disable-extensions", "--mute-audio",
        "--remote-debugging-port=%d" % port, "--user-data-dir=" + tmpdir,
        "--window-size=%d,%d" % (width, height), "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ws_url = None
        for _ in range(120):
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/json" % port, timeout=1) as r:
                    targets = json.loads(r.read().decode("utf-8"))
                pages = [t for t in targets if t.get("type") == "page"]
                if pages:
                    ws_url = pages[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                await asyncio.sleep(0.15)
        if not ws_url:
            raise RuntimeError("Chromium DevTools 未就绪")
        async with aiohttp.ClientSession() as sess:
            async with sess.ws_connect(ws_url, max_msg_size=0) as ws:
                state = {"id": 0}

                async def cmd(method, params=None):
                    state["id"] += 1
                    mid = state["id"]
                    await ws.send_json({"id": mid, "method": method, "params": params or {}})
                    while True:
                        msg = await ws.receive()
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            continue
                        data = json.loads(msg.data)
                        if data.get("id") == mid:
                            if "error" in data:
                                raise RuntimeError("CDP %s: %s" % (method, data["error"]))
                            return data.get("result", {})

                await cmd("Page.enable")
                await cmd("Emulation.setDeviceMetricsOverride",
                          {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": False})
                await cmd("Page.navigate", {"url": html_path.resolve().as_uri()})
                for _ in range(150):
                    res = await cmd("Runtime.evaluate", {"expression": "window.__ready===true", "returnByValue": True})
                    if (res.get("result") or {}).get("value") is True:
                        break
                    await asyncio.sleep(0.1)
                for i, t in enumerate(times):
                    await cmd("Runtime.evaluate", {"expression": "window.__seek(%.4f)" % t})
                    shot = await cmd("Page.captureScreenshot",
                                     {"format": "png", "captureBeyondViewport": False})
                    (out_dir / ("%s_%05d.png" % (prefix, i))).write_bytes(base64.b64decode(shot["data"]))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        shutil.rmtree(tmpdir, ignore_errors=True)


class WebDeckAdapter(Adapter):
    def build(self, args):
        wd = Path(args.workdir).expanduser().resolve()
        sb_path = wd / "design" / "storyboard.json"
        if not sb_path.is_file():
            _cli.fail(_cli.ERROR, "找不到 storyboard：%s" % sb_path)
        storyboard = read_json(sb_path, {}) or {}
        template, brand_dir = _load_template(wd)
        if not brand_dir.is_dir():
            _cli.fail(_cli.NEED_USER, "找不到品牌包目录：%s" % brand_dir)
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            _cli.fail(_cli.DEPS, "找不到 ffmpeg")
        kind = _kind(template.get("template_id"))
        timeline, total, audio = _prepare_audio(wd, storyboard, kind, ffmpeg)
        html, deck = _build_html(wd, storyboard, timeline, total, template, brand_dir, kind)
        write_json(wd / "package" / "timings.json", {
            "total": total, "fps": FPS, "audio": audio, "width": deck["width"], "height": deck["height"],
            "scenes": timeline, "html": str(html), "kind": kind, "version": deck["version"],
        })
        print("HTML 演示页已生成：%s（%s，%s，总时长 %.1fs，场景 %d）" % (
            html, deck["width"], deck["height"], total, len(timeline)))
        _cli.report(html=str(html), duration_s=total, scenes=len(timeline), audio=audio,
                    next="python engines/web-video-presentation/adapter.py preview --workdir %s" % wd)

    def preview(self, args):
        wd = Path(args.workdir).expanduser().resolve()
        tm = read_json(wd / "package" / "timings.json", {}) or {}
        if not tm:
            _cli.fail(_cli.ERROR, "先运行 build：缺 package/timings.json")
        stills = wd / "design" / "stills"
        stills.mkdir(parents=True, exist_ok=True)
        times = [round(tm["total"] * f, 2) for f in (0.08, 0.42, 0.82)]
        asyncio.run(_shoot(Path(tm["html"]), stills, tm["width"], tm["height"], times, prefix="still"))
        print("静帧已生成：%s" % stills)
        _cli.report(stills=[str(p) for p in sorted(stills.glob("still_*.png"))],
                    next="python engines/web-video-presentation/adapter.py render --workdir %s" % wd)

    def render(self, args):
        wd = Path(args.workdir).expanduser().resolve()
        tm = read_json(wd / "package" / "timings.json", {}) or {}
        if not tm:
            _cli.fail(_cli.ERROR, "先运行 build：缺 package/timings.json")
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            _cli.fail(_cli.DEPS, "找不到 ffmpeg")
        frames_dir = wd / "package" / "frames"
        if frames_dir.is_dir():
            shutil.rmtree(frames_dir)
        frames_dir.mkdir(parents=True)
        fps = tm.get("fps") or FPS
        n = int(round(tm["total"] * fps))
        times = [i / float(fps) for i in range(n)]
        asyncio.run(_shoot(Path(tm["html"]), frames_dir, tm["width"], tm["height"], times, prefix="f"))
        out = wd / "package" / "out" / "main.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
               "-framerate", str(fps), "-i", str(frames_dir / "f_%05d.png"),
               "-i", tm["audio"], "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest",
               "-movflags", "+faststart", str(out)]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0 or not out.is_file():
            _cli.fail(_cli.ERROR, "ffmpeg 合成失败：%s" % (r.stderr or "")[:400])
        shutil.rmtree(frames_dir, ignore_errors=True)
        print("成片已渲染：%s（%d 帧 · %.1fs · %dx%d）" % (out, n, tm["total"], tm["width"], tm["height"]))
        _cli.report(output=str(out), frames=n, duration_s=tm["total"], width=tm["width"], height=tm["height"],
                    next="python scripts/pipeline.py qc --workdir %s" % wd)

    def qc(self, args):
        wd = Path(args.workdir).expanduser().resolve()
        out = wd / "package" / "out" / "main.mp4"
        if not out.is_file():
            _cli.fail(_cli.ERROR, "找不到成片：%s" % out)
        print("引擎自检通过：%s（%d 字节）" % (out, out.stat().st_size))
        _cli.report(output=str(out), bytes=out.stat().st_size)


if __name__ == "__main__":
    run_adapter(WebDeckAdapter("web-video-presentation"))
