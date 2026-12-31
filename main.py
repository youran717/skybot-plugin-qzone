# SkyBOT 自有插件：QQ空间（纯标准库，不依赖 Pillow）
# 用法：
#   空间登录 <QQ号> <Cookie>   保存登录态（Cookie 需含 p_skey，在浏览器登录 qzone.qq.com 后复制）
#   发说说 <内容>
#   看说说 [QQ号]              不填看自己
# 登录态只存插件自身配置，不硬编码、不外发到腾讯以外的地址。
import json
import re
import urllib.parse
import urllib.request

from skybot import Star, command

UA = "Mozilla/5.0 (Linux; Android 11) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"


def _gtk(p_skey):
    h = 5381
    for c in p_skey:
        h += (h << 5) + ord(c)
    return h & 0x7FFFFFFF


def _cookie_val(cookie, name):
    m = re.search(r"(?:^|;\s*)" + re.escape(name) + r"=([^;]+)", cookie or "")
    return m.group(1) if m else ""


def _req(url, cookie, data=None):
    headers = {"User-Agent": UA, "Cookie": cookie, "Referer": "https://user.qzone.qq.com/"}
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=8) as r:
        return r.read().decode("utf-8", "ignore")


def _jsonp(text):
    m = re.search(r"\((\{.*\})\)\s*;?\s*$", text.strip(), re.S)
    return json.loads(m.group(1) if m else text)


class Main(Star):
    def _login(self):
        uin = self.context.config("uin", "")
        cookie = self.context.config("cookie", "")
        return uin, cookie

    @command("空间登录")
    def login(self, event):
        parts = event.text.split(None, 2)
        if len(parts) < 3:
            return "用法：空间登录 QQ号 Cookie（浏览器登录 qzone.qq.com 后复制 Cookie，需含 p_skey）"
        uin, cookie = parts[1].strip(), parts[2].strip()
        if not _cookie_val(cookie, "p_skey"):
            return "Cookie 里没找到 p_skey，复制完整 Cookie 再试。"
        self.context.set_config("uin", uin)
        self.context.set_config("cookie", cookie)
        return f"QQ空间登录态已保存（QQ {uin}），只存在本机插件配置里。"

    @command("发说说")
    def publish(self, event):
        content = event.text.split(None, 1)[1].strip() if len(event.text.split(None, 1)) > 1 else ""
        if not content:
            return "用法：发说说 内容"
        uin, cookie = self._login()
        if not cookie:
            return "还没配置登录态，先发：空间登录 QQ号 Cookie"
        gtk = _gtk(_cookie_val(cookie, "p_skey"))
        url = ("https://user.qzone.qq.com/proxy/domain/taotao.qzone.qq.com"
               f"/cgi-bin/emotion_cgi_publish_v6?g_tk={gtk}")
        data = {"syn_tweet_verson": "1", "paramstr": "1", "who": "1",
                "con": content, "feedversion": "1", "ver": "1",
                "ugc_right": "1", "to_sign": "0", "hostuin": uin,
                "code_version": "1", "format": "fs", "qzreferrer": f"https://user.qzone.qq.com/{uin}"}
        try:
            resp = _jsonp(_req(url, cookie, data))
        except Exception as e:
            return f"发说说失败：{e}（可能是登录态过期，重新空间登录）"
        if resp.get("code") == 0 or resp.get("tid"):
            return "说说已发布。"
        return f"发说说失败：{resp.get('message') or resp.get('msg') or resp}（登录态可能过期）"

    @command("看说说")
    def list_msg(self, event):
        parts = event.text.split()
        uin, cookie = self._login()
        target = parts[1] if len(parts) > 1 else uin
        if not cookie or not target:
            return "先配置登录态：空间登录 QQ号 Cookie"
        gtk = _gtk(_cookie_val(cookie, "p_skey"))
        qs = urllib.parse.urlencode({
            "uin": target, "ftype": 0, "sort": 0, "pos": 0, "num": 5,
            "replynum": 0, "g_tk": gtk, "callback": "_preloadCallback",
            "code_version": 1, "format": "jsonp", "need_private_comment": 1})
        url = ("https://user.qzone.qq.com/proxy/domain/taotao.qq.com"
               f"/cgi-bin/emotion_cgi_msglist_v6?{qs}")
        try:
            resp = _jsonp(_req(url, cookie))
        except Exception as e:
            return f"看说说失败：{e}（可能是登录态过期）"
        msgs = resp.get("msglist") or []
        if not msgs:
            return f"没拉到说说：{resp.get('message') or '对方可能没公开或登录态过期'}"
        lines = [f"QQ {target} 最近说说："]
        for m in msgs[:5]:
            text = re.sub(r"\[em\].*?\[/em\]", "", m.get("content") or "").strip() or "（图片/转发）"
            lines.append(f"- {text[:80]}")
        return "\n".join(lines)
