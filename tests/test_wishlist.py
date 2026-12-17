"""功能许愿池、永不过期 AI 加油包、通知中心、重复合并与更新日志导出的全链路回归测试。"""
from __future__ import annotations

from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import sessionmaker

from server import ai_budget
from server import auth as auth_mod
from server import billing as billing_mod
from server import bootstrap as bootstrap_mod
from server import config as server_config
from server import database as db_mod
from server import mailer as mailer_mod
from server import main as main_mod
from server.config import settings
from server.models import (
    LLMModel,
    UsageLog,
    User,
    UserNotification,
    Wish,
    WishComment,
    WishRewardLog,
    WishVote,
)
from server.routers import desktop_sync_routes, wishlist_routes


@pytest.fixture()
def app_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """构造完全隔离的临时 SQLite 数据库、临时上传目录与 FastAPI TestClient。"""
    db_file = tmp_path / "test_wishlist.db"
    test_engine = db_mod.build_engine(f"sqlite:///{db_file.as_posix()}")
    TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def _override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", TestSession)
    monkeypatch.setattr(bootstrap_mod, "engine", test_engine)
    monkeypatch.setattr(bootstrap_mod, "SessionLocal", TestSession)
    monkeypatch.setattr(server_config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "enable_captcha", False)
    monkeypatch.setattr(settings, "admin_password", "test-only-admin-password-123")
    monkeypatch.setattr(settings, "require_invite_code", False)
    monkeypatch.setattr(settings, "ip_register_limit_per_day", 100)
    monkeypatch.setattr(settings, "default_api_key", "sk-test-wishlist-key")
    monkeypatch.setattr(settings, "default_model", "mock-wishlist-model")

    # 清理进程内防抖和邮件计数避免用例间串扰
    with wishlist_routes._vote_debounce_lock:
        wishlist_routes._vote_debounce_ts.clear()
    with wishlist_routes._wish_email_counter_lock:
        wishlist_routes._wish_email_daily_counts.clear()

    main_mod.app.dependency_overrides[db_mod.get_db] = _override_get_db
    bootstrap_mod.init_db_and_seed(test_engine, TestSession)

    try:
        with TestClient(main_mod.app) as client:
            yield client, TestSession
    finally:
        main_mod.app.dependency_overrides.clear()
        test_engine.dispose()


def _register(client: TestClient, username: str, email: str | None = None, password: str = "pass123456") -> dict:
    payload = {"username": username, "password": password}
    if email:
        payload["email"] = email
    resp = client.post("/api/auth/register", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _login_admin(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def _auth_hdr(reg_data: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {reg_data['token']}"}


# ---------------------------------------------------------------------------
# 1. Schema 创建 & 老库幂等增量迁移
# ---------------------------------------------------------------------------
def test_schema_creation_and_idempotent_migrate_existing_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "admin_password", "test-only-admin-password-123")
    legacy_db = tmp_path / "legacy_users.db"
    eng = db_mod.build_engine(f"sqlite:///{legacy_db.as_posix()}")
    LegacySession = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    # 模拟老版本仅含基础字段的 users 表（缺少 5 个许愿池新列）
    with eng.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username VARCHAR(48) NOT NULL UNIQUE,
                    email VARCHAR(120) UNIQUE,
                    password_hash VARCHAR(256) NOT NULL,
                    role VARCHAR(16) NOT NULL DEFAULT 'user',
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    balance_micro_cny BIGINT NOT NULL DEFAULT 0,
                    total_spent_micro_cny BIGINT NOT NULL DEFAULT 0,
                    total_requests INTEGER NOT NULL DEFAULT 0,
                    register_ip VARCHAR(64) NOT NULL DEFAULT '',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    last_login_at DATETIME
                )
                """
            )
        )
        conn.execute(
            text(
                "INSERT INTO users (username, password_hash, role) VALUES ('legacy_exile', 'scrypt$aa$bb', 'user')"
            )
        )

    # 连续执行两次 init_db_and_seed 验证完全幂等且零丢数据
    bootstrap_mod.init_db_and_seed(eng, LegacySession)
    bootstrap_mod.init_db_and_seed(eng, LegacySession)

    insp = inspect(eng)
    user_cols = {c["name"] for c in insp.get_columns("users")}
    for col in ("bonus_text_quota", "bonus_vision_quota", "badges_json", "equipped_badge", "email_notify_wish"):
        assert col in user_cols

    tables = set(insp.get_table_names())
    for tbl in ("wishes", "wish_votes", "wish_comments", "wish_reward_logs", "user_notifications"):
        assert tbl in tables

    with LegacySession() as db:
        legacy = db.scalar(select(User).where(User.username == "legacy_exile"))
        assert legacy is not None
        assert legacy.bonus_text_quota == 0
        assert legacy.bonus_vision_quota == 0
        assert legacy.badges_json == "[]"
        assert legacy.equipped_badge == ""
        assert legacy.email_notify_wish is True

    eng.dispose()


# ---------------------------------------------------------------------------
# 2. 创建许愿、相似检索、频控（60s / 3条每天 / 重名）、投票、评论与锁定
# ---------------------------------------------------------------------------
def test_wish_lifecycle_similar_ratelimit_votes_comments_and_lock(app_client, monkeypatch: pytest.MonkeyPatch):
    client, _ = app_client
    u1 = _register(client, "exile_one")
    u2 = _register(client, "exile_two")
    admin_hdr = _login_admin(client)

    # 发布第一条许愿
    r1 = client.post(
        "/api/wishes",
        headers=_auth_hdr(u1),
        json={
            "title": "悬浮窗支持一键复制国服市集精确查价",
            "content": "希望在桌面悬浮窗悬停装备时，能够自动按国服词缀权重一键查价并显示历史成交区间。",
            "category": "desktop_overlay",
            "realm_scope": "cn",
            "source_client": "desktop",
            "client_version": "1.5.2",
        },
    )
    assert r1.status_code == 200, r1.text
    w1 = r1.json()["wish"]
    assert w1["vote_count"] == 1
    assert w1["has_voted"] is True
    assert w1["can_delete"] is True
    # 绝不泄漏内部字段
    for secret_key in ("priority_note", "internal_priority", "internal_effort", "client_ip"):
        assert secret_key not in w1

    # 相似许愿检索
    sim = client.get("/api/wishes/similar", params={"q": "悬浮窗国服市集查价", "category": "desktop_overlay"})
    assert sim.status_code == 200
    assert any(item["id"] == w1["id"] for item in sim.json()["items"])

    # 60 秒冷却拦截
    r_cool = client.post(
        "/api/wishes",
        headers=_auth_hdr(u1),
        json={"title": "冷却测试另一条建议标题", "content": "这是一条用于验证 60 秒冷却的描述文本内容。"},
    )
    assert r_cool.status_code == 429

    # 关闭冷却测试 24h 重名拦截 & 每日 3 条限制
    monkeypatch.setattr(wishlist_routes, "WISH_USER_COOLDOWN_SEC", 0)
    r_dup = client.post(
        "/api/wishes",
        headers=_auth_hdr(u1),
        json={"title": "悬浮窗支持一键复制国服市集精确查价", "content": "完全相同标题应当被 24 小时防刷拦截。"},
    )
    assert r_dup.status_code == 409

    for i in (2, 3):
        resp = client.post(
            "/api/wishes",
            headers=_auth_hdr(u1),
            json={"title": f"每日配额测试提案第 {i} 条", "content": f"这是一条足够长的提案描述文本编号 {i}。"},
        )
        assert resp.status_code == 200, resp.text

    # 第 4 条触发每日 3 条限制
    r4 = client.post(
        "/api/wishes",
        headers=_auth_hdr(u1),
        json={"title": "超出每日上限的第四条许愿", "content": "这条许愿应该返回 429 每日条数超限提示。"},
    )
    assert r4.status_code == 429

    # u2 投票助力 + 1.5s 防抖 + 取消投票
    v_add = client.post(f"/api/wishes/{w1['id']}/vote", headers=_auth_hdr(u2))
    assert v_add.status_code == 200
    assert v_add.json()["voted"] is True
    assert v_add.json()["vote_count"] == 2

    # 立即再点触发 1.5s 防抖
    v_fast = client.post(f"/api/wishes/{w1['id']}/vote", headers=_auth_hdr(u2))
    assert v_fast.status_code == 429

    # 取消防抖后再点应准确取消投票回落至 1
    monkeypatch.setattr(wishlist_routes, "VOTE_DEBOUNCE_SEC", 0)
    v_off = client.post(f"/api/wishes/{w1['id']}/vote", headers=_auth_hdr(u2))
    assert v_off.status_code == 200
    assert v_off.json()["voted"] is False
    assert v_off.json()["vote_count"] == 1

    # 评论 & 官方回复置顶 & 锁定评论
    monkeypatch.setattr(wishlist_routes, "COMMENT_USER_COOLDOWN_SEC", 0)
    c1 = client.post(
        f"/api/wishes/{w1['id']}/comments",
        headers=_auth_hdr(u2),
        json={"content": "强烈支持，国服查价现在确实要切屏很不方便！", "intent_tag": "endorse"},
    )
    assert c1.status_code == 200
    assert c1.json()["comment_count"] == 1

    # 已有评论后作者不可自行撤回
    del_fail = client.delete(f"/api/wishes/{w1['id']}", headers=_auth_hdr(u1))
    assert del_fail.status_code == 400

    # 管理员官方评论自动标 official 并置顶在详情最前，且通知作者
    c_off = client.post(
        f"/api/wishes/{w1['id']}/comments",
        headers=admin_hdr,
        json={"content": "收到！这个方案很清晰，下个版本优先安排对接。"},
    )
    assert c_off.status_code == 200
    assert c_off.json()["comment"]["is_official"] is True
    assert c_off.json()["comment"]["intent_tag"] == "official"

    detail = client.get(f"/api/wishes/{w1['id']}", headers=_auth_hdr(u1)).json()
    assert detail["comments"][0]["is_official"] is True

    # 锁定评论后普通用户被 403，管理员仍可回复
    mod_lock = client.patch(
        f"/api/admin/wishes/{w1['id']}/moderation",
        headers=admin_hdr,
        json={"comments_locked": True},
    )
    assert mod_lock.status_code == 200
    c_blocked = client.post(
        f"/api/wishes/{w1['id']}/comments",
        headers=_auth_hdr(u2),
        json={"content": "锁定后的尝试回复"},
    )
    assert c_blocked.status_code == 403
    c_admin_ok = client.post(
        f"/api/wishes/{w1['id']}/comments",
        headers=admin_hdr,
        json={"content": "锁定后官方仍可补充进度"},
    )
    assert c_admin_ok.status_code == 200

    # 无人投票无评论的 pending 许愿允许作者撤回
    r_solo = client.post(
        "/api/wishes",
        headers=_auth_hdr(u2),
        json={"title": "可自行撤回的临时测试提案", "content": "这是刚发出来还没有他人互动的提案。"},
    )
    solo_id = r_solo.json()["wish"]["id"]
    del_ok = client.delete(f"/api/wishes/{solo_id}", headers=_auth_hdr(u2))
    assert del_ok.status_code == 200
    assert client.get(f"/api/wishes/{solo_id}").status_code == 404


# ---------------------------------------------------------------------------
# 3. 截图上传魔数校验 & 安全响应头 & 附件白名单
# ---------------------------------------------------------------------------
def test_image_upload_magic_bytes_and_safe_headers(app_client):
    client, _ = app_client
    u = _register(client, "img_tester")
    hdr = _auth_hdr(u)

    # 合法 PNG 魔数
    valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    up_ok = client.post(
        "/api/wishes/upload-image",
        headers=hdr,
        files={"file": ("shot.png", valid_png, "image/png")},
    )
    assert up_ok.status_code == 200, up_ok.text
    url = up_ok.json()["url"]
    assert url.startswith("/api/wishes/uploads/") and url.endswith(".png")

    # 伪装 .png 的 HTML/XSS 文件必须拒绝
    fake_png = b"<html><script>alert(1)</script></html>"
    up_fake = client.post(
        "/api/wishes/upload-image",
        headers=hdr,
        files={"file": ("evil.png", fake_png, "image/png")},
    )
    assert up_fake.status_code == 400

    # 超出 2MB 限制返回 413
    oversized = b"\x89PNG\r\n\x1a\n" + (b"0" * (2 * 1024 * 1024 + 16))
    up_big = client.post(
        "/api/wishes/upload-image",
        headers=hdr,
        files={"file": ("big.png", oversized, "image/png")},
    )
    assert up_big.status_code == 413

    # 读取上传图片具备安全响应头
    got = client.get(url)
    assert got.status_code == 200
    assert got.headers.get("x-content-type-options") == "nosniff"
    assert got.headers.get("content-security-policy") == "default-src 'none'"
    assert got.content == valid_png

    # 非法文件名 / 路径遍历拒绝
    assert client.get("/api/wishes/uploads/not-a-valid-hex.png").status_code == 404

    # 许愿仅接受本站上传 URL，拒绝外链
    bad_wish = client.post(
        "/api/wishes",
        headers=hdr,
        json={
            "title": "携带非法外链附件的提案测试",
            "content": "试图挂载外部链接图片应被严格拦截返回 400。",
            "attachments": ["https://evil.example.com/a.png"],
        },
    )
    assert bad_wish.status_code == 400

    good_wish = client.post(
        "/api/wishes",
        headers=hdr,
        json={
            "title": "携带合规截图附件的提案测试",
            "content": "附带刚刚通过魔数校验上传的本站截图附件。",
            "attachments": [url],
        },
    )
    assert good_wish.status_code == 200
    assert good_wish.json()["wish"]["attachments"] == [url]


# ---------------------------------------------------------------------------
# 4. 站长分诊：Target-Delta 幂等激励、热心助力官自动解锁、通知聚合与勋章佩戴、邮件退订
# ---------------------------------------------------------------------------
def test_admin_triage_target_delta_idempotency_catalyst_notifications_and_badges(
    app_client, monkeypatch: pytest.MonkeyPatch
):
    client, Session = app_client
    monkeypatch.setattr(wishlist_routes, "WISH_USER_COOLDOWN_SEC", 0)
    monkeypatch.setattr(wishlist_routes, "WISH_USER_DAILY_LIMIT", 20)
    monkeypatch.setattr(wishlist_routes, "WISH_IP_DAILY_LIMIT", 50)
    monkeypatch.setattr(wishlist_routes, "VOTE_DEBOUNCE_SEC", 0)

    author = _register(client, "wish_author", email="author@example.com")
    voter = _register(client, "super_voter")
    admin_hdr = _login_admin(client)

    # 配置假 SMTP 并拦截底层发信，验证异步邮件与一键退订
    sent_mails: list[tuple] = []
    monkeypatch.setattr(
        mailer_mod,
        "send_email_raw",
        lambda cfg, to_email, subject, html_body, text_body, timeout=18: sent_mails.append(
            (to_email, subject, html_body, text_body)
        ),
    )
    with Session() as db:
        mailer_mod.save_email_config(
            db,
            {
                "smtp_host": "smtp.mock.local",
                "smtp_port": 465,
                "smtp_use_ssl": True,
                "smtp_user": "bot@poe2lab.cc",
                "smtp_password": "secret-password",
                "smtp_from_email": "bot@poe2lab.cc",
                "smtp_from_name": "PoE2 Lab",
            },
        )

    # 发布 5 条许愿并让 super_voter 全部助力投票（测试第 5 条上线解锁 catalyst 勋章 & 聚合弹窗）
    wish_ids: list[int] = []
    for idx in range(1, 6):
        r = client.post(
            "/api/wishes",
            headers=_auth_hdr(author),
            json={
                "title": f"共创核心功能提案第 {idx} 项",
                "content": f"详细描述第 {idx} 项核心功能痛点与 PoE2 1.0 预期改进效果。",
                "category": "ai_craft_build",
            },
        )
        assert r.status_code == 200, r.text
        wid = r.json()["wish"]["id"]
        wish_ids.append(wid)
        vr = client.post(f"/api/wishes/{wid}/vote", headers=_auth_hdr(voter))
        assert vr.status_code == 200

    # 对第 1 条执行采纳 + 激励发放 + 内部备注 + 邮件播报
    triage_payload = {
        "status": "planned",
        "target_version": "v1.6.0",
        "official_reply": "方案非常实用，已纳入 v1.6.0 重点开发！",
        "internal_priority": "P0",
        "internal_effort": "M",
        "priority_note": "仅站长可见的排期备注",
        "reward_text_bonus": 30,
        "reward_vision_bonus": 20,
        "reward_badge": "pioneer",
        "send_email": True,
    }
    t1 = client.post(f"/api/admin/wishes/{wish_ids[0]}/triage", headers=admin_hdr, json=triage_payload)
    assert t1.status_code == 200, t1.text
    assert t1.json()["reward_delta"]["text"] == 30
    assert t1.json()["reward_delta"]["vision"] == 20
    assert t1.json()["reward_delta"]["badge_unlocked"] == "pioneer"
    assert t1.json()["email_queued"] is True
    assert len(sent_mails) == 1
    assert "author@example.com" == sent_mails[0][0]

    # 公开列表绝不泄漏内部字段
    pub_list = client.get("/api/wishes").json()["items"]
    for item in pub_list:
        assert "priority_note" not in item
        assert "internal_priority" not in item
        assert "internal_effort" not in item

    # 幂等性验证：管理员重复提交完全相同的分诊请求，绝对不能双倍发放！
    t1_again = client.post(f"/api/admin/wishes/{wish_ids[0]}/triage", headers=admin_hdr, json=triage_payload)
    assert t1_again.status_code == 200
    assert t1_again.json()["reward_delta"]["text"] == 0
    assert t1_again.json()["reward_delta"]["vision"] == 0
    assert t1_again.json()["reward_delta"]["badge_unlocked"] == ""

    with Session() as db:
        u_obj = db.get(User, author["user"]["id"])
        assert u_obj.bonus_text_quota == 30
        assert u_obj.bonus_vision_quota == 20
        assert u_obj.equipped_badge == "pioneer"
        logs = db.scalars(select(WishRewardLog).where(WishRewardLog.wish_id == wish_ids[0])).all()
        assert len(logs) == 1
        notifs = db.scalars(
            select(UserNotification).where(
                UserNotification.user_id == u_obj.id,
                UserNotification.kind == "wish_adopted",
            )
        ).all()
        assert len(notifs) == 1

    # 增量补发：上线时提高目标奖励到 text=50, vision=30, badge=cocreator -> 仅补差额 +20/+10
    t1_ship = client.post(
        f"/api/admin/wishes/{wish_ids[0]}/triage",
        headers=admin_hdr,
        json={
            "status": "shipped",
            "shipped_version": "v1.6.0",
            "reward_text_bonus": 50,
            "reward_vision_bonus": 30,
            "reward_badge": "cocreator",
            "notify_voters": True,
        },
    )
    assert t1_ship.status_code == 200
    assert t1_ship.json()["reward_delta"]["text"] == 20
    assert t1_ship.json()["reward_delta"]["vision"] == 10
    assert t1_ship.json()["reward_delta"]["badge_unlocked"] == "cocreator"
    assert t1_ship.json()["voters_notified"] == 1

    with Session() as db:
        u_obj = db.get(User, author["user"]["id"])
        assert u_obj.bonus_text_quota == 50
        assert u_obj.bonus_vision_quota == 30

    # 勋章佩戴切换与广场露出
    b_bad = client.post("/api/users/me/badge", headers=_auth_hdr(author), json={"badge": "bug_hunter"})
    assert b_bad.status_code == 400
    b_ok = client.post("/api/users/me/badge", headers=_auth_hdr(author), json={"badge": "cocreator"})
    assert b_ok.status_code == 200
    assert b_ok.json()["equipped_badge"] == "cocreator"
    assert b_ok.json()["equipped_badge_label"] == "流放共创者"

    # 发布一条公开构筑，验证 BD 广场返回 author_badge
    sh = client.post(
        "/api/shares",
        headers=_auth_hdr(author),
        json={
            "title": "共创者专属 BD 分享",
            "answer_md": "# 构筑详情\n实战测试强无敌",
            "is_public": True,
            "confirmed": True,
        },
    )
    assert sh.status_code == 200
    assert sh.json()["share"]["author_badge"] == "cocreator"
    assert sh.json()["share"]["author_badge_label"] == "流放共创者"
    plaza = client.get("/api/shares").json()["items"]
    mine_share = next(x for x in plaza if x["share_id"] == sh.json()["share"]["share_id"])
    assert mine_share["author_badge"] == "cocreator"

    # 上线剩余 4 条许愿 -> 触发 voter 自动解锁 catalyst（热心助力官）+ 聚合多条 wish_voted_shipped 弹窗
    for wid in wish_ids[1:]:
        ts = client.post(
            f"/api/admin/wishes/{wid}/triage",
            headers=admin_hdr,
            json={"status": "shipped", "shipped_version": "v1.6.0", "notify_voters": True},
        )
        assert ts.status_code == 200

    # 检查 voter 解锁了 catalyst 勋章
    me_voter = client.get("/api/auth/me", headers=_auth_hdr(voter)).json()
    assert "catalyst" in me_voter["user"]["badges"]
    assert me_voter["user"]["equipped_badge"] == "catalyst"

    # 确认 voter 收到聚合的 wish_voted_shipped 弹窗（先确认掉最新的）
    cel = me_voter["notifications"]["celebration"]
    assert cel is not None
    if cel["kind"] == "wish_voted_shipped":
        assert cel["aggregated"] is True and cel["count"] == 5
        ack = client.post(f"/api/notifications/{cel['id']}/ack-popup", headers=_auth_hdr(voter))
        assert ack.status_code == 200
        # 聚合 ack 一次性清空全部 5 条 wish_voted_shipped 弹窗
        next_cel = ack.json()["notifications"]["celebration"]
        assert next_cel is None or next_cel["kind"] != "wish_voted_shipped"
    else:
        # 最新一条是 catalyst 勋章弹窗，ack 之后应露出聚合的 5 条 wish_voted_shipped
        ack1 = client.post(f"/api/notifications/{cel['id']}/ack-popup", headers=_auth_hdr(voter))
        assert ack1.status_code == 200
        cel2 = ack1.json()["notifications"]["celebration"]
        assert cel2 is not None and cel2["kind"] == "wish_voted_shipped"
        assert cel2["aggregated"] is True and cel2["count"] == 5
        ack2 = client.post(f"/api/notifications/{cel2['id']}/ack-popup", headers=_auth_hdr(voter))
        assert ack2.status_code == 200
        assert ack2.json()["notifications"]["celebration"] is None

    # 测试 HMAC 邮件退订链路
    uid = author["user"]["id"]
    bad_unsub = client.get("/api/notifications/unsubscribe", params={"uid": uid, "sig": "deadbeef"})
    assert bad_unsub.status_code == 400
    good_sig = wishlist_routes.make_unsub_sig(uid)
    ok_unsub = client.get("/api/notifications/unsubscribe", params={"uid": uid, "sig": good_sig})
    assert ok_unsub.status_code == 200
    with Session() as db:
        assert db.get(User, uid).email_notify_wish is False


# ---------------------------------------------------------------------------
# 5. 永不过期加油包扣减引擎（文本 + 视觉 + 失败零扣减 + 付费模式保值 + 报错诊断修 Bug）
# ---------------------------------------------------------------------------
def test_bonus_quota_consumption_text_vision_and_error_safety(app_client):
    client, Session = app_client
    reg = _register(client, "quota_hero")
    uid = reg["user"]["id"]
    hdr = _auth_hdr(reg)

    with Session() as db:
        billing_mod.save_quota_policy(db, free_beta_mode=True, daily_free_ai_calls=2, guest_daily_free_ai_calls=1)
        u = db.get(User, uid)
        u.bonus_text_quota = 3
        u.bonus_vision_quota = 2
        db.commit()
        model = db.scalar(select(LLMModel).limit(1))
        assert model is not None

        # 初始状态：每日 2 + 加油包 3 = 总可用 5
        q0 = ai_budget.get_user_daily_quota(db, uid)
        assert q0["daily_limit"] == 2
        assert q0["remaining_today"] == 2
        assert q0["bonus_remaining"] == 3
        assert q0["total_available"] == 5

        # 消耗每日免费 2 次（不碰加油包）
        for _ in range(2):
            b = ai_budget.reserve(db, uid, model, mode="single")
            db.commit()
            billing_mod.settle_chat_usage(
                db, user_id=uid, conversation_id="", model_cfg=model, mode="single",
                usage_summary={"prompt_tokens": 100, "completion_tokens": 50, "calls_count": 1},
                status="ok", budget=b,
            )
        q2 = ai_budget.get_user_daily_quota(db, uid)
        assert q2["remaining_today"] == 0
        assert q2["bonus_remaining"] == 3
        assert q2["total_available"] == 3

        # 失败调用（status="error"）绝对不扣加油包！
        b_err = ai_budget.reserve(db, uid, model, mode="single")
        db.commit()
        billing_mod.settle_chat_usage(
            db, user_id=uid, conversation_id="", model_cfg=model, mode="single",
            usage_summary={"prompt_tokens": 100, "completion_tokens": 0, "calls_count": 1},
            status="error", error_msg="upstream timeout", budget=b_err,
        )
        assert db.get(User, uid).bonus_text_quota == 3

        # 今日免费耗尽后，单智能体成功调用无缝扣减 1 次加油包 (3 -> 2)
        b3 = ai_budget.reserve(db, uid, model, mode="single")
        db.commit()
        billing_mod.settle_chat_usage(
            db, user_id=uid, conversation_id="", model_cfg=model, mode="single",
            usage_summary={"prompt_tokens": 100, "completion_tokens": 60, "calls_count": 1},
            status="ok", budget=b3,
        )
        assert db.get(User, uid).bonus_text_quota == 2

        # 多专家模式（权重 2）成功调用扣减 2 次加油包 (2 -> 0)
        b4 = ai_budget.reserve(db, uid, model, mode="multi")
        db.commit()
        billing_mod.settle_chat_usage(
            db, user_id=uid, conversation_id="", model_cfg=model, mode="multi",
            usage_summary={"prompt_tokens": 200, "completion_tokens": 100, "calls_count": 2},
            status="ok", budget=b4,
        )
        assert db.get(User, uid).bonus_text_quota == 0

        # 全部耗尽后 reserve 抛出 429 并引导许愿池
        with pytest.raises(Exception) as exc_info:
            ai_budget.reserve(db, uid, model, mode="single")
        assert getattr(exc_info.value, "status_code", None) == 429
        assert "许愿池" in str(getattr(exc_info.value, "detail", ""))

        # 付费模式下（free_beta=False 且余额为 0）持有文本加油包仍可免费抵扣且不扣余额
        billing_mod.save_quota_policy(db, free_beta_mode=False, daily_free_ai_calls=2, guest_daily_free_ai_calls=1)
        u = db.get(User, uid)
        u.balance_micro_cny = 0
        u.bonus_text_quota = 2
        db.commit()
        ok_bal, _ = billing_mod.precheck_user_balance(db, uid)
        assert ok_bal is True
        b_paid = ai_budget.reserve(db, uid, model, mode="single")
        db.commit()
        charged, bal_after = billing_mod.settle_chat_usage(
            db, user_id=uid, conversation_id="", model_cfg=model, mode="single",
            usage_summary={"prompt_tokens": 1000, "completion_tokens": 500, "calls_count": 1},
            status="ok", budget=b_paid,
        )
        assert charged == 0
        assert bal_after == 0
        assert db.get(User, uid).bonus_text_quota == 1

        # 切回免费模式测试视觉加油包（30 次每日免费 + 2 次加油包）
        billing_mod.save_quota_policy(db, free_beta_mode=True, daily_free_ai_calls=20, guest_daily_free_ai_calls=3)
        for _ in range(billing_mod.MEMBER_DAILY_VISION_LIMIT):
            db.add(UsageLog(user_id=uid, model_slug=model.slug, mode="craft_ocr", status="ok"))
        db.commit()

        vq = desktop_sync_routes.get_vision_quota(db, db.get(User, uid), "127.0.0.1")
        assert vq["remaining_today"] == 0
        assert vq["bonus_remaining"] == 2
        assert vq["total_available"] == 2

        # 视觉 OCR 失败不扣视觉加油包
        billing_mod.settle_chat_usage(
            db, user_id=uid, conversation_id="", model_cfg=model, mode="craft_ocr",
            usage_summary={"prompt_tokens": 100, "completion_tokens": 0, "calls_count": 1},
            status="error",
        )
        assert db.get(User, uid).bonus_vision_quota == 2

        # 视觉 OCR 成功 2 次扣完视觉加油包 (2 -> 1 -> 0)
        for expected_left in (1, 0):
            billing_mod.settle_chat_usage(
                db, user_id=uid, conversation_id="", model_cfg=model, mode="craft_ocr",
                usage_summary={"prompt_tokens": 100, "completion_tokens": 20, "calls_count": 1},
                status="ok",
            )
            assert db.get(User, uid).bonus_vision_quota == expected_left

    # 视觉配额 + 视觉加油包全部耗尽后，/vision/scan 与 /craft/import_image 均返回 429
    tiny_png_b64 = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    r_vis = client.post("/api/workshop/vision/scan", headers=hdr, json={"mode": "item", "image_data_url": tiny_png_b64})
    assert r_vis.status_code == 429
    r_ocr = client.post("/api/craft/import_image", headers=hdr, json={"image_data_url": tiny_png_b64})
    assert r_ocr.status_code == 429

    # 纯文本 /api/workshop/diagnose 绝不应被耗尽的视觉配额误杀（修复历史 Bug）
    with mock.patch("server.routers.workshop_routes.execute_agent_chat") as m_chat:
        m_chat.return_value = ({"reply": "本地诊断修复方案"}, {"prompt_tokens": 50, "completion_tokens": 20, "calls_count": 1}, 0.2)
        r_diag = client.post(
            "/api/workshop/diagnose",
            headers=hdr,
            json={"tool": "filter", "error_text": "Line 12: Unknown rule BaseType", "use_ai": True},
        )
        assert r_diag.status_code == 200, r_diag.text
        assert r_diag.json()["ai_status"] == "ok"


# ---------------------------------------------------------------------------
# 6. 重复合并（去重迁移投票 + 精准净重算）与 Unmerge 精准回退
# ---------------------------------------------------------------------------
def test_duplicate_merge_dedup_votes_and_unmerge_exact_rollback(app_client, monkeypatch: pytest.MonkeyPatch):
    client, _ = app_client
    monkeypatch.setattr(wishlist_routes, "WISH_USER_COOLDOWN_SEC", 0)
    monkeypatch.setattr(wishlist_routes, "VOTE_DEBOUNCE_SEC", 0)

    u1 = _register(client, "merge_u1")
    u2 = _register(client, "merge_u2")
    u3 = _register(client, "merge_u3")
    u4 = _register(client, "merge_u4")
    admin_hdr = _login_admin(client)

    # 目标主帖：u1 创建 + u2 投票 => {u1, u2} 共 2 票
    tgt = client.post(
        "/api/wishes",
        headers=_auth_hdr(u1),
        json={"title": "过滤器支持自定义声音文件路径导入", "content": "希望网页过滤器工坊支持配置本地自定义提示音效文件。"},
    ).json()["wish"]
    assert client.post(f"/api/wishes/{tgt['id']}/vote", headers=_auth_hdr(u2)).json()["vote_count"] == 2

    # 重复子帖：u3 创建 + u2(重叠) + u4(新增) 投票 => {u3, u2, u4} 共 3 票
    src = client.post(
        "/api/wishes",
        headers=_auth_hdr(u3),
        json={"title": "掉落过滤器能否自定义本地音效路径", "content": "想在过滤规则里使用自己的 mp3/wav 掉落音效文件。"},
    ).json()["wish"]
    client.post(f"/api/wishes/{src['id']}/vote", headers=_auth_hdr(u2))
    assert client.post(f"/api/wishes/{src['id']}/vote", headers=_auth_hdr(u4)).json()["vote_count"] == 3

    # 管理员相似合并候选接口应精确预览 net_new_votes = 2 (u3, u4), overlap_votes = 1 (u2)
    cand_resp = client.get(f"/api/admin/wishes/{src['id']}/similar", headers=admin_hdr)
    assert cand_resp.status_code == 200
    matched = next(c for c in cand_resp.json()["items"] if c["id"] == tgt["id"])
    assert matched["net_new_votes"] == 2
    assert matched["overlap_votes"] == 1
    assert matched["projected_vote_count"] == 4

    # 执行合并
    m_resp = client.post(
        f"/api/admin/wishes/{src['id']}/merge",
        headers=admin_hdr,
        json={"target_wish_id": tgt["id"], "note": "同类音效提案合并"},
    )
    assert m_resp.status_code == 200, m_resp.text
    m_data = m_resp.json()
    assert m_data["migrated_votes"] == 2
    assert m_data["target_vote_count"] == 4
    assert m_data["target_merged_count"] == 1

    # 公开列表不再出现已合并子帖，详情带 merged_into，对已合并子帖投票被拒
    pub_ids = [w["id"] for w in client.get("/api/wishes").json()["items"]]
    assert tgt["id"] in pub_ids and src["id"] not in pub_ids
    src_detail = client.get(f"/api/wishes/{src['id']}").json()
    assert src_detail["merged_into"]["id"] == tgt["id"]
    assert client.post(f"/api/wishes/{src['id']}/vote", headers=_auth_hdr(u1)).status_code == 400

    # 执行 Unmerge 精准回退：只撤回从 src 迁移的 u3/u4 票，u2 原有投票完好保留在主帖！
    um_resp = client.post(f"/api/admin/wishes/{src['id']}/unmerge", headers=admin_hdr)
    assert um_resp.status_code == 200, um_resp.text
    um_data = um_resp.json()
    assert um_data["rolled_back_votes"] == 2
    assert um_data["target_vote_count"] == 2
    assert um_data["target_merged_count"] == 0
    assert um_data["source_vote_count"] == 3

    src_after = client.get(f"/api/wishes/{src['id']}").json()["wish"]
    assert src_after["status"] == "pending"
    assert src_after["merged_into_id"] is None
    assert src_after["comments_locked"] is False


# ---------------------------------------------------------------------------
# 7. 更新日志导出（qq / md / bbs + 含合并子帖共创 @credits）& 汇总页
# ---------------------------------------------------------------------------
def test_export_changelog_formats_and_merged_credits(app_client, monkeypatch: pytest.MonkeyPatch):
    client, Session = app_client
    monkeypatch.setattr(wishlist_routes, "WISH_USER_COOLDOWN_SEC", 0)
    monkeypatch.setattr(wishlist_routes, "VOTE_DEBOUNCE_SEC", 0)

    main_author = _register(client, "main_builder")
    merged_author = _register(client, "merged_helper")
    admin_hdr = _login_admin(client)

    w_main = client.post(
        "/api/wishes",
        headers=_auth_hdr(main_author),
        json={"title": "仓库估价支持一键导出 CSV 账单", "content": "方便赛季搬砖玩家复盘每日净收入曲线并导出表格。"},
    ).json()["wish"]
    w_child = client.post(
        "/api/wishes",
        headers=_auth_hdr(merged_author),
        json={"title": "希望刷图账本能够导出 Excel 或 CSV", "content": "想把每天的刷图通货流水导出来自己算收益。"},
    ).json()["wish"]

    assert client.post(
        f"/api/admin/wishes/{w_child['id']}/merge",
        headers=admin_hdr,
        json={"target_wish_id": w_main["id"]},
    ).status_code == 200

    ship_resp = client.post(
        f"/api/admin/wishes/{w_main['id']}/triage",
        headers=admin_hdr,
        json={
            "status": "shipped",
            "shipped_version": "v1.7.0",
            "official_reply": "CSV 一键导出已上线，快去仓库账本试试！",
            "reward_text_bonus": 25,
            "reward_merged_authors": True,
        },
    )
    assert ship_resp.status_code == 200
    assert ship_resp.json()["reward_delta"]["merged_authors_rewarded"] == 1

    # 被合并作者收到 +10 文本答谢包，且再次保存不重复发放
    with Session() as db:
        assert db.get(User, merged_author["user"]["id"]).bonus_text_quota == 10
    ship_again = client.post(
        f"/api/admin/wishes/{w_main['id']}/triage",
        headers=admin_hdr,
        json={"status": "shipped", "shipped_version": "v1.7.0", "reward_merged_authors": True},
    )
    assert ship_again.json()["reward_delta"]["merged_authors_rewarded"] == 0

    for fmt in ("qq", "md", "bbs"):
        exp = client.get(
            "/api/admin/wishes/export-changelog",
            headers=admin_hdr,
            params={"version": "v1.7.0", "format": fmt, "include_merged_credits": True},
        )
        assert exp.status_code == 200, exp.text
        body = exp.json()
        assert body["version"] == "v1.7.0"
        assert body["wish_count"] == 1
        assert "main_builder" in body["credits"]
        assert "merged_helper" in body["credits"]
        assert "@main_builder" in body["text"]
        assert "@merged_helper" in body["text"]

    # 公开汇总接口含路线图、版本更新墙与共创名人堂
    summ = client.get("/api/wishes/summary").json()
    assert summ["stats"]["shipped"] == 1
    assert any(v["version"] == "v1.7.0" and "merged_helper" in v["credits"] for v in summ["changelog_versions"])
    assert any(h["username"] == "main_builder" for h in summ["hall_of_fame"])


# ---------------------------------------------------------------------------
# 8. /api/auth/me 通知摘要 & /api/admin/overview pending_wishes_count
# ---------------------------------------------------------------------------
def test_auth_me_notifications_and_admin_overview_pending_wishes(app_client, monkeypatch: pytest.MonkeyPatch):
    client, _ = app_client
    monkeypatch.setattr(wishlist_routes, "WISH_USER_COOLDOWN_SEC", 0)
    u = _register(client, "overview_exile")
    admin_hdr = _login_admin(client)

    # 初始未登录 /api/auth/me 通知为空结构
    guest_me = client.get("/api/auth/me").json()
    assert guest_me["notifications"] == {"unread_count": 0, "celebration": None}

    # 发布 2 条待评估许愿，隐藏其中 1 条
    w1 = client.post(
        "/api/wishes",
        headers=_auth_hdr(u),
        json={"title": "公开可见的待评估许愿一条", "content": "用来测试管理后台概览 pending_wishes_count 统计准确性。"},
    ).json()["wish"]
    w2 = client.post(
        "/api/wishes",
        headers=_auth_hdr(u),
        json={"title": "将被隐藏的待评估许愿二条", "content": "被隐藏的许愿不应当计入 pending_wishes_count 徽标。"},
    ).json()["wish"]
    client.patch(f"/api/admin/wishes/{w2['id']}/moderation", headers=admin_hdr, json={"is_hidden": True})

    ov1 = client.get("/api/admin/overview", headers=admin_hdr)
    assert ov1.status_code == 200
    assert ov1.json()["pending_wishes_count"] == 1

    # 采纳 w1 后 pending 归 0，且用户 /api/auth/me 立刻看到未读数 + celebration 弹窗 + 新加油包
    client.post(
        f"/api/admin/wishes/{w1['id']}/triage",
        headers=admin_hdr,
        json={"status": "planned", "reward_text_bonus": 15, "reward_badge": "pioneer"},
    )
    ov2 = client.get("/api/admin/overview", headers=admin_hdr).json()
    assert ov2["pending_wishes_count"] == 0

    me = client.get("/api/auth/me", headers=_auth_hdr(u)).json()
    assert me["user"]["bonus_text_quota"] == 15
    assert me["user"]["equipped_badge"] == "pioneer"
    assert me["user"]["equipped_badge_label"] == "先驱建言人"
    assert me["quota"]["bonus_remaining"] == 15
    assert me["quota"]["total_available"] == me["quota"]["remaining_today"] + 15
    assert me["notifications"]["unread_count"] == 1
    assert me["notifications"]["celebration"]["kind"] == "wish_adopted"

    # 标记全部已读 + 确认弹窗后清零
    cid = me["notifications"]["celebration"]["id"]
    assert client.post(f"/api/notifications/{cid}/ack-popup", headers=_auth_hdr(u)).status_code == 200
    assert client.post("/api/notifications/read", headers=_auth_hdr(u), json={"all": True}).json()["unread_count"] == 0
    me_after = client.get("/api/auth/me", headers=_auth_hdr(u)).json()
    assert me_after["notifications"] == {"unread_count": 0, "celebration": None}
