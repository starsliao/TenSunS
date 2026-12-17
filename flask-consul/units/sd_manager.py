#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""Prometheus HTTP Service Discovery (http_sd_configs) for TenSunS.

Design (same lightweight idea as prometheus-cloud-sd):
- Prometheus only talks to TenSunS over HTTP, it never needs Consul or a Consul token.
- Target groups are built from the services already registered in Consul by TenSunS.
- An in-memory snapshot is refreshed lazily with a TTL; no database is used.
- If Consul is temporarily unavailable, the last good snapshot is still served.
"""
import json
import re
import threading
import time

import requests

from config import consul_token, consul_url, sd_refresh_interval, sd_token
from units.config_log import logger

CONSUL_TIMEOUT = 15
_headers = {'X-Consul-Token': consul_token}

# resource key -> aliases / self-hosted service names / cloud service name suffixes
RESOURCE_MAP = {
    'node': {
        'aliases': ['ecs', 'ec2'],
        'services': ['selfnode_exporter'],
        'suffixes': ['_ecs'],
        'engine': 'node',
    },
    'mysql': {
        'aliases': ['rds', 'db'],
        'services': ['selfrds_exporter'],
        'suffixes': ['_rds'],
        'engine': 'mysql',
    },
    'redis': {
        'aliases': [],
        'services': ['selfredis_exporter'],
        'suffixes': ['_redis'],
        'engine': 'redis',
    },
    'es': {
        'aliases': ['elasticsearch'],
        'services': ['selfes_exporter'],
        'suffixes': ['_es'],
        'engine': 'es',
    },
    'kafka': {
        'aliases': [],
        'services': ['selfkafka_exporter'],
        'suffixes': ['_kafka'],
        'engine': 'kafka',
    },
    'lightserver': {
        'aliases': ['lighthouse', 'light'],
        'services': [],
        'suffixes': ['_lightserver'],
        'engine': 'lightserver',
    },
    'blackbox': {
        'aliases': ['blackbox_exporter'],
        'services': ['blackbox_exporter'],
        'suffixes': [],
        'engine': 'blackbox',
    },
}

_ALIAS_MAP = {}
for _key, _meta in RESOURCE_MAP.items():
    _ALIAS_MAP[_key] = _key
    for _alias in _meta['aliases']:
        _ALIAS_MAP[_alias] = _key

# Prometheus label names must match [a-zA-Z_][a-zA-Z0-9_]*
_LABEL_NAME_RE = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')

_lock = threading.Lock()
_refresh_lock = threading.Lock()
_snapshot = {key: [] for key in RESOURCE_MAP}
_status = {
    'ready': False,
    'last_refresh': 0.0,
    'last_success': 0.0,
    'last_error': '',
}


def normalize_resource(resource):
    return _ALIAS_MAP.get((resource or '').strip().lower())


def valid_resource(resource):
    return normalize_resource(resource) is not None


def _safe_label_name(key):
    name = re.sub(r'[^a-zA-Z0-9_]', '_', str(key))
    if not _LABEL_NAME_RE.match(name):
        name = f'_{name}'
    return name


def _stringify(value):
    if value is None:
        return ''
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (list, tuple)):
        return ','.join(str(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _match_resource(service_name):
    for key, meta in RESOURCE_MAP.items():
        if service_name in meta['services']:
            return key
    for key, meta in RESOURCE_MAP.items():
        for suffix in meta['suffixes']:
            if suffix and service_name.endswith(suffix):
                return key
    return None


def _target(service, resource):
    meta = service.get('Meta') or {}
    if resource == 'blackbox':
        return meta.get('instance') or ''
    address = service.get('Address') or ''
    port = service.get('Port')
    if address and port:
        if ':' in address and not address.startswith('['):
            address = f'[{address}]'
        try:
            return f'{address}:{int(port)}'
        except (TypeError, ValueError):
            return f'{address}:{port}'
    return meta.get('instance') or address or ''


def _build_group(service, resource):
    meta = service.get('Meta') or {}
    tags = service.get('Tags') or []
    target = _target(service, resource)
    if not target:
        return None
    labels = {}
    for key, value in meta.items():
        text = _stringify(value)
        if text == '':
            continue
        labels[_safe_label_name(key)] = text
    service_name = service.get('Service') or ''
    labels['service'] = service_name
    # Keep the historical TenSunS meaning of cservice: the Consul service name.
    labels['cservice'] = service_name
    labels['engine'] = RESOURCE_MAP[resource]['engine']
    labels['resource_type'] = RESOURCE_MAP[resource]['engine']
    is_off = 'OFF' in tags or _stringify(meta.get('stat')).lower() == 'off'
    return {'targets': [target], 'labels': labels}, is_off


def _build_snapshot(services):
    snapshot = {key: [] for key in RESOURCE_MAP}
    for service_id, service in (services or {}).items():
        if not isinstance(service, dict):
            continue
        service_name = service.get('Service') or service_id
        resource = _match_resource(service_name)
        if not resource:
            continue
        built = _build_group(service, resource)
        if built:
            snapshot[resource].append(built)
    return snapshot


def _refresh():
    started = time.time()
    try:
        response = requests.get(
            f'{consul_url}/agent/services',
            headers=_headers,
            timeout=CONSUL_TIMEOUT,
        )
        response.raise_for_status()
        new_snapshot = _build_snapshot(response.json())
    except Exception as e:
        with _lock:
            _status['last_refresh'] = started
            _status['last_error'] = str(e)
        logger.error(f'【HTTP SD】刷新Consul服务快照失败: {e}')
        return False
    with _lock:
        _snapshot.clear()
        _snapshot.update(new_snapshot)
        _status['ready'] = True
        _status['last_refresh'] = started
        _status['last_success'] = started
        _status['last_error'] = ''
    return True


def ensure_refresh(force=False):
    """Refresh the snapshot when it is older than sd_refresh_interval.

    Concurrent requests never block on Consul unless there is no snapshot yet;
    while one thread refreshes, other threads keep serving the old snapshot.
    """
    now = time.time()
    with _lock:
        has_snapshot = _status['ready']
        fresh = has_snapshot and (now - _status['last_refresh']) < sd_refresh_interval
    if fresh and not force:
        return True
    acquired = _refresh_lock.acquire(blocking=False)
    if acquired:
        try:
            with _lock:
                if (_status['ready']
                        and (time.time() - _status['last_refresh']) < sd_refresh_interval
                        and not force):
                    return True
            _refresh()
        finally:
            _refresh_lock.release()
        # A failed refresh keeps the last good snapshot: keep serving it.
        with _lock:
            return _status['ready']
    if has_snapshot:
        return True
    # First request after startup: wait for the initial refresh.
    with _refresh_lock:
        pass
    with _lock:
        return _status['ready']


def is_ready():
    with _lock:
        return _status['ready']


def get_groups(resource, include_off=False, request_args=None):
    """Return HTTP SD target groups for a resource, or None when not ready."""
    resource = normalize_resource(resource)
    if not resource:
        return None
    if not ensure_refresh():
        return None
    with _lock:
        groups = list(_snapshot.get(resource, []))
    args = request_args or {}
    services = (args.get('services') or '').strip()
    if services:
        wanted = {item.strip() for item in services.split(',') if item.strip()}
        groups = [item for item in groups if item[0]['labels'].get('service') in wanted]
    for key in ('vendor', 'account', 'region', 'group', 'os'):
        value = (args.get(key) or '').strip()
        if value:
            groups = [item for item in groups if item[0]['labels'].get(key) == value]
    result = []
    for group, is_off in groups:
        if is_off and not include_off:
            continue
        result.append(group)
    return result


def _iso(timestamp):
    if not timestamp:
        return ''
    return time.strftime('%Y-%m-%dT%H:%M:%S%z', time.localtime(timestamp))


def status():
    with _lock:
        return {
            'ready': _status['ready'],
            'last_refresh': _iso(_status['last_refresh']),
            'last_success': _iso(_status['last_success']),
            'last_error': _status['last_error'],
            'refresh_interval': sd_refresh_interval,
            'auth_enabled': bool(sd_token),
            'resources': {key: len(value) for key, value in _snapshot.items()},
            'endpoints': {key: f'/api/sd/{key}' for key in RESOURCE_MAP},
        }
