#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""Prometheus HTTP Service Discovery endpoints.

Prometheus >= 2.27 can read these endpoints with http_sd_configs, for example:
    http_sd_configs:
      - url: 'http://tensuns:1026/api/sd/redis'
        refresh_interval: 30s

The endpoints are intentionally not protected by the Web login token because
Prometheus needs a stable, non-expiring credential. Set the optional
``sd_token`` environment variable to require a static bearer token.
"""
import json

from flask import Blueprint, Response, request

from config import sd_token
from units import sd_manager

blueprint = Blueprint('sd', __name__)


def _authorized():
    if not sd_token:
        return True
    authorization = request.headers.get('Authorization', '')
    return (authorization == f'Bearer {sd_token}'
            or request.args.get('token') == sd_token)


def _json(payload, status=200):
    return Response(
        json.dumps(payload, ensure_ascii=False),
        status=status,
        mimetype='application/json',
        headers={'Cache-Control': 'no-store'},
    )


def _index():
    if not _authorized():
        return _json({'error': 'unauthorized'}, 401)
    sd_manager.ensure_refresh()
    return _json(sd_manager.status())


def _resource(resource):
    if not _authorized():
        return _json({'error': 'unauthorized'}, 401)
    if not sd_manager.valid_resource(resource):
        return _json({
            'error': f'unknown resource: {resource}',
            'resources': list(sd_manager.RESOURCE_MAP.keys()),
        }, 404)
    include_off = (request.args.get('include_off') or '').lower() in ('1', 'true', 'yes', 'on')
    groups = sd_manager.get_groups(resource, include_off=include_off, request_args=request.args)
    if groups is None:
        return _json({
            'error': 'service discovery is not ready',
            'status': sd_manager.status(),
        }, 503)
    return _json(groups)


@blueprint.route('/api/sd', methods=['GET'])
def api_sd_index():
    return _index()


@blueprint.route('/api/sd/<resource>', methods=['GET'])
def api_sd_resource(resource):
    return _resource(resource)


# Short aliases when Prometheus talks to the Flask port (2026) directly.
# The standard nginx deployment only proxies /api/, so /api/sd/... is preferred.
@blueprint.route('/sd', methods=['GET'])
def sd_index():
    return _index()


@blueprint.route('/sd/<resource>', methods=['GET'])
def sd_resource(resource):
    return _resource(resource)
