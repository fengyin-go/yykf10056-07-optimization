"""领域校验异常：路由层把它转成可读的失败回执。"""
from __future__ import annotations


class ServiceError(Exception):
    """业务规则不满足时抛出，携带给用户看的原因。"""
