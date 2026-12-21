//! Kivi motion helper：把 `packs/motion-kit.json` 的原语实现成纯函数（时间 t ∈ [0,1]）。
//!
//! 用法：在 `lib.rs` 里用 `frame.animate(&fframes::timeline!(at t0 => t1, animate 0.0_f32 => 1.0, Easing::Linear))`
//! 取得 0..1 的进度，再交给这里的函数换算成位移/缩放/透明度/数值。
//! 所有函数只看输入进度，不读真实时钟，保证可跳帧、可重复渲染。
//! 与 `engines/fframes/capabilities.json` 的 primitive 一一对应。

/// 线性插值。
pub fn lerp(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t.clamp(0.0, 1.0)
}

/// ease-out-cubic（入场默认缓动）。
pub fn ease_out(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    1.0 - (1.0 - t).powi(3)
}

/// ease-in-out-cubic（位移/推拉）。
pub fn ease_in_out(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    if t < 0.5 {
        4.0 * t * t * t
    } else {
        1.0 - (-2.0 * t + 2.0).powi(3) / 2.0
    }
}

/// ease-out-back（弹入回弹，overshoot 默认 1.70158）。
pub fn ease_out_back(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    let c1 = 1.70158_f32;
    let c3 = c1 + 1.0;
    1.0 + c3 * (t - 1.0).powi(3) + c1 * (t - 1.0).powi(2)
}

/// kenburns：素材缓慢推近。返回缩放的绝对倍率。
pub fn kenburns(from: f32, to: f32, t: f32) -> f32 {
    lerp(from, to, ease_in_out(t))
}

/// pan：裁切窗口内平移，返回偏移比例（-1..1 对应整幅素材的位移量）。
pub fn pan(from: f32, to: f32, t: f32) -> f32 {
    lerp(from, to, ease_in_out(t))
}

/// punch-in：冲击变焦，t=1 时回到 1.0。
pub fn punch_in(scale: f32, t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    if t < 0.35 {
        lerp(1.0, scale, ease_out(t / 0.35))
    } else {
        lerp(scale, 1.0, ease_out((t - 0.35) / 0.65))
    }
}

/// slam：主标题砸入。返回 1.25→1.0 的缩放。
pub fn slam(from_scale: f32, t: f32) -> f32 {
    lerp(from_scale, 1.0, ease_out_back(t))
}

/// pop：元素弹入。返回 0.6→1.06→1.0 的缩放。
pub fn pop(from_scale: f32, overshoot: f32, t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    if t < 0.7 {
        lerp(from_scale, overshoot, ease_out_back(t / 0.7))
    } else {
        lerp(overshoot, 1.0, ease_out((t - 0.7) / 0.3))
    }
}

/// slide-in：从侧边滑入，返回像素偏移（0 表示到位）。
pub fn slide_in(distance: f32, t: f32) -> f32 {
    distance * (1.0 - ease_out_back(t))
}

/// rise：淡入上移，返回像素偏移（0 表示到位）。
pub fn rise(distance: f32, t: f32) -> f32 {
    distance * (1.0 - ease_out(t))
}

/// count-up：数字滚动，返回当前应显示的数值。
pub fn count_up(from: f32, to: f32, t: f32) -> f32 {
    lerp(from, to, ease_out(t))
}

/// highlight-box：高亮块生长，返回 0..1 的宽度比例。
pub fn highlight_box(t: f32) -> f32 {
    ease_in_out(t)
}

/// stamp：印章从 1.4 倍砸到 1.0。
pub fn stamp(from_scale: f32, t: f32) -> f32 {
    lerp(from_scale, 1.0, ease_out(t))
}

/// shake：只抖一次的位移（像素），t 从 0 到 1 回到 0。
pub fn shake(amplitude: f32, cycles: f32, t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    amplitude * (1.0 - t) * (t * cycles * std::f32::consts::TAU).sin()
}

/// pulse：强调一次，1.0 → amount → 1.0。
pub fn pulse(amount: f32, t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    if t < 0.5 {
        lerp(1.0, amount, ease_out(t / 0.5))
    } else {
        lerp(amount, 1.0, ease_out((t - 0.5) / 0.5))
    }
}

/// stagger-list：第 index 项在 step 间隔下的局部进度（0..1）。
pub fn stagger_progress(t: f32, index: usize, step: f32, duration: f32) -> f32 {
    let start = index as f32 * step;
    ((t - start) / duration.max(0.01)).clamp(0.0, 1.0)
}

/// type-on：逐字打出，返回应显示的字符数。
pub fn type_on(total_chars: usize, chars_per_second: f32, elapsed: f32) -> usize {
    ((elapsed * chars_per_second).floor() as usize).min(total_chars)
}
