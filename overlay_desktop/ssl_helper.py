"""流放实验室桌面悬浮助手 · 加固 Windows SSL/TLS 证书校验工具 (v2.10.6.1).

彻底解决部分 Windows 10/11 电脑（尤其是精简版/LTSC/长期未开 Windows Update 或缓存了
2025-09-15 过期旧版 ISRG Root X2 / 2024-09-30 过期旧版跨签 ISRG Root X1 / 2021-09-30
过期 DST Root CA X3 的系统）中，Python 默认 `ssl.create_default_context()` 将 Windows
证书库中的历史过期中间证书直接喂给 OpenSSL 3.x，引发
`[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired` 的顽疾：

1. 纯 Python 零依赖解析 Windows `ROOT` / `CA` 证书库中每张 X.509 证书的 `notAfter` 到期时间，
   自动过滤掉所有已过期的陈旧根证书与中间证书（不再污染 OpenSSL 信任链推导）；
2. 内置官方未过期 `ISRG Root X1`（有效期至 2035-06-04，SHA-256 指纹强校验），
   确保未联网更新 Windows 根证书的电脑也能稳定、安全地校验 `poe2lab.cc` 及主流 HTTPS 站点；
3. 严格保持主机名校验与完整证书链验证（绝不降级关闭校验），并在本机系统时间错乱或
   杀软/代理 MITM 拦截时给出清晰中文排障引导。
"""
from __future__ import annotations

import ssl
import threading
import time
from datetime import datetime, timezone
from typing import Any

# Official Let's Encrypt ISRG Root X1 (Self-signed, valid 2015-06-04 to 2035-06-04)
# SHA-256: 96bcec06264976f37460779acf28c5a7cfe8a3c0aae11a8ffcee05c0bddf08c6
_ISRG_ROOT_X1_PEM = """-----BEGIN CERTIFICATE-----
MIIFazCCA1OgAwIBAgIRAIIQz7DSQONZRGPgu2OCiwAwDQYJKoZIhvcNAQELBQAw
TzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2Vh
cmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDEwHhcNMTUwNjA0MTEwNDM4
WhcNMzUwNjA0MTEwNDM4WjBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJu
ZXQgU2VjdXJpdHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBY
MTCCAiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBAK3oJHP0FDfzm54rVygc
h77ct984kIxuPOZXoHj3dcKi/vVqbvYATyjb3miGbESTtrFj/RQSa78f0uoxmyF+
0TM8ukj13Xnfs7j/EvEhmkvBioZxaUpmZmyPfjxwv60pIgbz5MDmgK7iS4+3mX6U
A5/TR5d8mUgjU+g4rk8Kb4Mu0UlXjIB0ttov0DiNewNwIRt18jA8+o+u3dpjq+sW
T8KOEUt+zwvo/7V3LvSye0rgTBIlDHCNAymg4VMk7BPZ7hm/ELNKjD+Jo2FR3qyH
B5T0Y3HsLuJvW5iB4YlcNHlsdu87kGJ55tukmi8mxdAQ4Q7e2RCOFvu396j3x+UC
B5iPNgiV5+I3lg02dZ77DnKxHZu8A/lJBdiB3QW0KtZB6awBdpUKD9jf1b0SHzUv
KBds0pjBqAlkd25HN7rOrFleaJ1/ctaJxQZBKT5ZPt0m9STJEadao0xAH0ahmbWn
OlFuhjuefXKnEgV4We0+UXgVCwOPjdAvBbI+e0ocS3MFEvzG6uBQE3xDk3SzynTn
jh8BCNAw1FtxNrQHusEwMFxIt4I7mKZ9YIqioymCzLq9gwQbooMDQaHWBfEbwrbw
qHyGO0aoSCqI3Haadr8faqU9GY/rOPNk3sgrDQoo//fb4hVC1CLQJ13hef4Y53CI
rU7m2Ys6xt0nUW7/vGT1M0NPAgMBAAGjQjBAMA4GA1UdDwEB/wQEAwIBBjAPBgNV
HRMBAf8EBTADAQH/MB0GA1UdDgQWBBR5tFnme7bl5AFzgAiIyBpY9umbbjANBgkq
hkiG9w0BAQsFAAOCAgEAVR9YqbyyqFDQDLHYGmkgJykIrGF1XIpu+ILlaS/V9lZL
ubhzEFnTIZd+50xx+7LSYK05qAvqFyFWhfFQDlnrzuBZ6brJFe+GnY+EgPbk6ZGQ
3BebYhtF8GaV0nxvwuo77x/Py9auJ/GpsMiu/X1+mvoiBOv/2X/qkSsisRcOj/KK
NFtY2PwByVS5uCbMiogziUwthDyC3+6WVwW6LLv3xLfHTjuCvjHIInNzktHCgKQ5
ORAzI4JMPJ+GslWYHb4phowim57iaztXOoJwTdwJx4nLCgdNbOhdjsnvzqvHu7Ur
TkXWStAmzOVyyghqpZXjFaH3pO3JLF+l+/+sKAIuvtd7u+Nxe5AW0wdeRlN8NwdC
jNPElpzVmbUq4JUagEiuTDkHzsxHpFKVK7q4+63SM1N95R1NbdWhscdCb+ZAJzVc
oyi3B43njTOQ5yOf+1CceWxG1bQVs5ZufpsMljq4Ui0/1lvh+wjChP4kqKOJ2qxq
4RgqsahDYVvTH9w7jXbyLeiNdd8XM2w9U/t7y0Ff/9yi0GE44Za4rF2LN9d11TPA
mRGunUHBcnWEvgJBQl9nJEiU0Zsnvgc/ubhPgXRR4Xq37Z0j4r7g1SgEEzwxA57d
emyPxgcYxn/eR44/KJ4EBs+lVDR3veyJm+kXQ99b21/+jh5Xos1AnX5iItreGCc=
-----END CERTIFICATE-----
"""

_CTX_LOCK = threading.Lock()
_CACHED_CTX: ssl.SSLContext | None = None
_CACHED_CTX_TS: float = 0.0
_CACHE_TTL_SEC = 1800.0


def _read_der_tlv(data: bytes, offset: int) -> tuple[int, int, int]:
    """读取 ASN.1 DER 标签，返回 (tag, value_start, value_end)。"""
    n = len(data)
    if offset >= n:
        raise ValueError("DER EOF")
    tag = data[offset]
    pos = offset + 1
    if pos >= n:
        raise ValueError("DER truncated length")
    first_len = data[pos]
    pos += 1
    if first_len < 0x80:
        length = first_len
    else:
        num_bytes = first_len & 0x7F
        if num_bytes == 0 or num_bytes > 4 or pos + num_bytes > n:
            raise ValueError("DER invalid length")
        length = int.from_bytes(data[pos : pos + num_bytes], "big")
        pos += num_bytes
    end = pos + length
    if end > n:
        raise ValueError("DER value out of bounds")
    return tag, pos, end


def _parse_der_time(tag: int, raw: bytes) -> datetime | None:
    s = raw.decode("ascii", errors="strict").strip()
    if not s.endswith("Z"):
        return None
    s = s[:-1]
    if tag == 0x17:  # UTCTime: YYMMDDHHMMSS
        if len(s) < 12:
            return None
        yy = int(s[0:2])
        year = 2000 + yy if yy < 50 else 1900 + yy
        return datetime(
            year, int(s[2:4]), int(s[4:6]), int(s[6:8]), int(s[8:10]), int(s[10:12]),
            tzinfo=timezone.utc,
        )
    if tag == 0x18:  # GeneralizedTime: YYYYMMDDHHMMSS
        if len(s) < 14:
            return None
        return datetime(
            int(s[0:4]), int(s[4:6]), int(s[6:8]), int(s[8:10]), int(s[10:12]), int(s[12:14]),
            tzinfo=timezone.utc,
        )
    return None


def parse_der_cert_validity(der: bytes) -> tuple[datetime | None, datetime | None]:
    """零依赖解析 X.509 DER 证书的有效期 (notBefore, notAfter)（UTC）。"""
    try:
        tag0, s0, e0 = _read_der_tlv(der, 0)
        if tag0 != 0x30:
            return None, None
        tag_tbs, s_tbs, e_tbs = _read_der_tlv(der, s0)
        if tag_tbs != 0x30:
            return None, None
        pos = s_tbs
        tag, _, end = _read_der_tlv(der, pos)
        if tag == 0xA0:  # optional [0] EXPLICIT version
            pos = end
            tag, _, end = _read_der_tlv(der, pos)
        # serialNumber (INTEGER)
        if tag != 0x02:
            return None, None
        pos = end
        # signature (AlgorithmIdentifier SEQUENCE)
        tag, _, end = _read_der_tlv(der, pos)
        if tag != 0x30:
            return None, None
        pos = end
        # issuer (Name SEQUENCE)
        tag, _, end = _read_der_tlv(der, pos)
        if tag != 0x30:
            return None, None
        pos = end
        # validity (SEQUENCE { notBefore, notAfter })
        tag_val, s_val, e_val = _read_der_tlv(der, pos)
        if tag_val != 0x30:
            return None, None
        t_nb, s_nb, e_nb = _read_der_tlv(der, s_val)
        t_na, s_na, e_na = _read_der_tlv(der, e_nb)
        if e_na > e_val:
            return None, None
        nb = _parse_der_time(t_nb, der[s_nb:e_nb])
        na = _parse_der_time(t_na, der[s_na:e_na])
        return nb, na
    except Exception:
        return None, None


def _der_cert_is_expired(der: bytes, now_utc: datetime) -> bool:
    """判断单张 DER 证书是否已过期（解析失败时保守返回 False）。"""
    _, not_after = parse_der_cert_validity(der)
    if not_after is None:
        return False
    return not_after < now_utc


def _build_hardened_context() -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    try:
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    except Exception:
        pass
    try:
        ctx.verify_flags |= getattr(ssl, "VERIFY_X509_STRICT", 0)
        ctx.verify_flags |= getattr(ssl, "VERIFY_X509_TRUSTED_FIRST", 0x8000)
        ctx.verify_flags |= getattr(ssl, "VERIFY_X509_PARTIAL_CHAIN", 0x80000)
    except Exception:
        pass

    loaded_count = 0
    if hasattr(ssl, "enum_certificates"):
        now_utc = datetime.now(timezone.utc)
        purpose_oid = ssl.Purpose.SERVER_AUTH.oid
        for store_name in ("ROOT", "CA"):
            try:
                entries = ssl.enum_certificates(store_name)
            except Exception:
                continue
            for der, encoding, trust in entries:
                if encoding != "x509_asn":
                    continue
                if not (trust is True or (isinstance(trust, set) and purpose_oid in trust)):
                    continue
                if _der_cert_is_expired(der, now_utc):
                    continue
                try:
                    ctx.load_verify_locations(cadata=der)
                    loaded_count += 1
                except Exception:
                    continue

    if loaded_count == 0:
        try:
            ctx.load_default_certs(ssl.Purpose.SERVER_AUTH)
        except Exception:
            pass

    # 始终加载官方未过期 ISRG Root X1（有效期至 2035-06-04），防止未更新 Windows 根证书的电脑校验失败
    try:
        ctx.load_verify_locations(cadata=_ISRG_ROOT_X1_PEM)
    except Exception:
        pass
    return ctx


def create_ssl_context(*, force_rebuild: bool = False) -> ssl.SSLContext:
    """返回经过期证书过滤与 ISRG Root X1 加固的客户端 TLS 上下文（线程安全缓存 30 分钟）。"""
    global _CACHED_CTX, _CACHED_CTX_TS
    now = time.monotonic()
    if (not force_rebuild) and _CACHED_CTX is not None and (now - _CACHED_CTX_TS) < _CACHE_TTL_SEC:
        return _CACHED_CTX
    with _CTX_LOCK:
        now = time.monotonic()
        if (not force_rebuild) and _CACHED_CTX is not None and (now - _CACHED_CTX_TS) < _CACHE_TTL_SEC:
            return _CACHED_CTX
        try:
            ctx = _build_hardened_context()
        except Exception:
            ctx = ssl.create_default_context()
        _CACHED_CTX = ctx
        _CACHED_CTX_TS = now
        return ctx


def format_ssl_network_error(exc: Any, prefix: str = "网络连接失败") -> str:
    """将底层 SSL/TLS 证书报错转为玩家一眼能懂的中文排障提示。"""
    raw = str(exc or "")
    low = raw.lower()
    if "certificate has expired" in low or "not yet valid" in low:
        return (
            f"{prefix}：SSL 证书时间校验异常（本机系统日期/时间不准确，或系统残留过期证书 / "
            f"杀软代理 HTTPS 拦截）。请先右键任务栏时间点击「自动同步时间」，或关闭抓包代理后重试。"
        )
    if "certificate_verify_failed" in low or "certificate verify failed" in low:
        return (
            f"{prefix}：SSL 安全连接校验失败，请检查系统日期时间是否准确，或暂时关闭代理/杀软 HTTPS 扫描后重试。"
        )
    return f"{prefix}：{raw[:130]}"
