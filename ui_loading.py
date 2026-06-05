from __future__ import annotations

import streamlit as st


def render_loading_overlay(message: str = "正在处理，请稍等") -> None:
    st.markdown(
        f"""
        <style>
        .n1learn-loading-overlay {{
            position: fixed;
            inset: 0;
            z-index: 999999;
            display: flex;
            align-items: center;
            justify-content: center;
            background: rgba(8, 13, 24, 0.72);
            backdrop-filter: blur(4px);
            pointer-events: auto;
        }}
        .n1learn-loading-card {{
            width: min(82vw, 360px);
            min-height: 210px;
            border: 1px solid rgba(148, 163, 184, 0.36);
            border-radius: 12px;
            background: #0f172a;
            box-shadow: 0 24px 80px rgba(0, 0, 0, 0.42);
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            gap: 18px;
            color: #f8fafc;
            text-align: center;
            padding: 28px;
        }}
        .n1learn-loading-spinner {{
            width: 84px;
            height: 84px;
            border-radius: 50%;
            border: 8px solid rgba(148, 163, 184, 0.28);
            border-top-color: #60a5fa;
            animation: n1learn-spin 0.9s linear infinite;
        }}
        .n1learn-loading-title {{
            font-size: 20px;
            font-weight: 700;
            line-height: 1.35;
        }}
        .n1learn-loading-subtitle {{
            font-size: 14px;
            color: #cbd5e1;
            line-height: 1.5;
        }}
        @keyframes n1learn-spin {{
            to {{ transform: rotate(360deg); }}
        }}
        </style>
        <div class="n1learn-loading-overlay">
            <div class="n1learn-loading-card">
                <div class="n1learn-loading-spinner"></div>
                <div class="n1learn-loading-title">{message}</div>
                <div class="n1learn-loading-subtitle">请不要重复点击或刷新页面。</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
