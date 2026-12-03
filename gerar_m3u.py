#!/usr/bin/env python3
"""Runtime ao vivo -> M3U SS IPTV. Python 3.10+, somente biblioteca padrão."""
import argparse
import concurrent.futures
import copy
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent
SITE = 'https://www.runtime.tv/'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

class FetchError(Exception):
    def __init__(self, message, code=0):
        super().__init__(message)
        self.code = code


def fetch(url, headers=None, timeout=25, limit=20_000_000):
    h = {'User-Agent': UA, 'Accept-Language': 'pt-BR,pt;q=0.9,en;q=0.7'}
    h.update(headers or {})
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read(limit + 1)
                if len(b) > limit:
                    raise FetchError('Resposta excedeu limite de tamanho')
                return b, r.geturl()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt:
                raise FetchError('HTTP ' + str(e.code), e.code) from e
        except (OSError, urllib.error.URLError) as e:
            if attempt:
                raise FetchError('Rede/timeout: ' + str(e)) from e
        time.sleep(1)


def read_json(path, default=None):
    if not path.exists():
        return copy.deepcopy(default)
    # JSON inválido nunca deve reiniciar os contadores silenciosamente.
    return json.loads(path.read_text(encoding='utf-8'))


def atomic_text(path, value):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(value, encoding='utf-8', newline='\n')
    os.replace(tmp, path)


def save_json(path, value):
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + '\n')


class RuntimeAPI:
    def __init__(self, country):
        self.country = country
        text = fetch(SITE + 'pt-br/')[0].decode('utf-8', 'replace')
        m = re.search(r'<script[^>]*data-drupal-selector="drupal-settings-json"[^>]*>(.*?)</script>', text, re.S)
        if not m:
            raise FetchError('Configuração pública do site não encontrada; lista preservada')
        settings = json.loads(m.group(1))['codesbasePublic']['options']
        self.base = settings['api'].rstrip('/')
        self.version = settings.get('version', 13)
        self.headers = {'ottera-referrer': SITE, 'ottera-cs-auth': settings.get('cs_auth_token', '')}
        self.audit = []

    def text(self, endpoint, params=None, regional=True):
        q = {'version': self.version, 'platform': 'web', 'language': 'pt-br',
             'device_type': 'desktop', 'timestamp': int(time.time()), 'timezone': 'America/Sao_Paulo'}
        if regional:
            q['force_country_code'] = self.country
        q.update(params or {})
        return fetch(self.base + '/' + endpoint + '?' + urllib.parse.urlencode(q), self.headers)[0].decode('utf-8', 'replace')

    def call(self, endpoint, params=None):
        d = json.loads(self.text(endpoint, params))
        if 'error' in d or d.get('code') in (401, 403):
            raise FetchError('API recusou consulta: ' + str(d.get('error', d.get('message'))))
        return d

    def paginate(self, endpoint, params):
        objects = {}
        offset = 0
        pages = []
        seen_pages = set()
        for _ in range(500):
            d = self.call(endpoint, {**params, 'start': offset, 'max': 100, 'image_width': 366})
            batch = d.get('objects')
            if not isinstance(batch, list):
                raise FetchError('API retornou catálogo inválido')
            signature = tuple(str(o.get('id')) for o in batch)
            if batch and signature in seen_pages:
                raise FetchError('Paginação repetida; coleta incompleta, lista preservada')
            seen_pages.add(signature)
            pages.append({'inicio': offset, 'anunciados': d.get('total_results'), 'retornados': len(batch)})
            for o in batch:
                if o.get('id'):
                    objects[str(o['id'])] = o
            if not batch:
                self.audit.append({'endpoint': endpoint, 'parametros': params, 'paginas': pages,
                                   'fim_confirmado': True, 'objetos_unicos': len(objects)})
                return list(objects.values())
            offset += len(batch)
        raise FetchError('Limite de segurança da paginação alcançado; coleta incompleta')

    def discover(self):
        # O site usa dois objetos para cada transmissão: linear_channel e video.
        # A consulta dos dois índices evita depender só da vitrine da página inicial.
        raw = self.paginate('getobjects', {'object_type': 'linear_channel'})
        videos = self.paginate('getobjects', {'object_type': 'video', 'video_type': 'linear'})
        video_by_channel = {}
        orphan = []
        for v in videos:
            cid = v.get('linear_channel_id')
            if cid:
                video_by_channel[str(cid)] = v
            else:
                orphan.append({'id': v['id'], 'nome': v.get('name'), 'motivo': 'Objeto sem linear_channel_id'})
        found = {}
        for o in raw:
            cid = str(o.get('linear_channel_id') or o['id'])
            v = video_by_channel.get(cid, {})
            allowed = [a.get('code') for a in o.get('allowed_countries', []) if isinstance(a, dict)]
            if allowed and self.country not in allowed:
                continue
            meta = v.get('meta') or o.get('meta') or {}
            cats = list(dict.fromkeys(c['name'].strip() for c in meta.get('categories', []) if c.get('name', '').strip()))
            # Não traduz categorias nem inventa gêneros.
            found[cid] = {'id': cid, 'video_id': str(v.get('id', '')), 'nome': (v.get('name') or o.get('name') or cid).strip(),
                          'categorias': cats or ['Sem categoria'], 'logo': o.get('logo') or v.get('logo') or o.get('thumbnail_url', ''),
                          'pagina': urllib.parse.urljoin(SITE, v.get('url') or o.get('url') or ''),
                          'idioma': meta.get('langcode', ''), 'paises_permitidos': allowed}
        if not found:
            raise FetchError('Nenhum canal encontrado. Lista anterior preservada.')
        # Um objeto linear novo sem par video continua no inventário e será sondado.
        return found, orphan

    def stream_urls(self, ch):
        if not ch.get('video_id'):
            return [], 'Sem objeto de reprodução associado'
        s = self.text('embeddedVideoPlayer', {
            'id': ch['video_id'], 'div_id': 'video_player', 'partner': 'internal', 'player': 'kt',
            'content_page_url': ch.get('pagina') or SITE, 'mute': '1', 'auto_play[desktop]': '1',
            'auto_play[mobile]': '1', 'preferred_bitrate': '1500', 'max_bitrate': '2500'}, regional=False)
        # Apenas leitura do script público do player; não executa JavaScript.
        urls = []
        for quote, value in re.findall(r'url\s*:\s*([\x22\x27])(https?://.*?)\1', s, re.S):
            # A URL não é HTML: preservar &timestamp (unescape o transformaria em ×).
            value = value.replace('\\/', '/').replace('\\u0026', '&').replace('&amp;', '&')
            if '.m3u8' in value and value not in urls:
                urls.append(value)
        msg = 'Player não forneceu HLS'
        if 'Code: 599' in s or 'Code: 598' in s:
            msg = 'Player recusou acesso; possível região/permissão (não é falha do canal)'
        return urls, '' if urls else msg


def hls_variants(text, base):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    out = []
    for i, line in enumerate(lines):
        if line.startswith('#EXT-X-STREAM-INF:'):
            target = next((x for x in lines[i+1:] if not x.startswith('#')), '')
            res = re.search(r'RESOLUTION=(\d+)x(\d+)', line)
            bw = re.search(r'(?:^|,)BANDWIDTH=(\d+)', line.split(':', 1)[1])
            if target and res and ('avc1' in line or 'CODECS=' not in line):
                out.append({'url': urllib.parse.urljoin(base, target), 'altura': int(res[2]),
                            'largura': int(res[1]), 'banda': int(bw[1]) if bw else 0,
                            'audio_separado': bool(re.search(r'(?:^|,)AUDIO="', line))})
    return out


def direct_feed(segment_urls):
    """Endereço do próprio canal, obtido do caminho dos segmentos.

    O intermediário de anúncios (stream.ads.ottera.tv/cl/…) expõe os mesmos
    segmentos do canal. O feed direto é o manifesto irmão desses segmentos.
    """
    for u in segment_urls:
        parts = urllib.parse.urlsplit(u)
        m = re.match(r'^(.*/)([^/]+)/\d+/[^/]+\.(?:ts|m4s|mp4)$', parts.path)
        if not m:
            continue
        return urllib.parse.urlunsplit((parts.scheme or 'https', parts.netloc, m.group(1) + m.group(2) + '.m3u8', '', ''))
    return ''


def check_stream(url, ffmpeg, height, workdir):
    try:
        data, actual = fetch(url)
        text = data.decode('utf-8-sig', 'replace')
        if not text.lstrip().startswith('#EXTM3U'):
            return {'status': 'inativo', 'motivo': 'Resposta não é manifesto HLS'}
        publish_url = url
        selected = actual
        for _ in range(4):
            variants = hls_variants(text, selected)
            if not variants:
                break
            below = [v for v in variants if v['altura'] <= height]
            chosen = max(below or variants, key=lambda v: (v['altura'], v['banda'])) if below else min(variants, key=lambda v: v['altura'])
            # Nunca publica uma variante de vídeo sem áudio se o HLS o separa.
            # Seleção até 720p para testar. Publicar o ponto de entrada original:
            # filhos de Amagi/OTTera podem ser URLs de sessão temporárias.
            selected = chosen['url']
            data, selected = fetch(selected)
            text = data.decode('utf-8-sig', 'replace')
        if '#EXT-X-KEY:' in text and 'METHOD=NONE' not in text:
            return {'status': 'inconclusivo', 'motivo': 'Stream criptografado: não processado'}
        segment_urls = [urllib.parse.urljoin(selected, l.strip()) for l in text.splitlines()
                        if l.strip() and not l.lstrip().startswith('#')]
        if not segment_urls:
            return {'status': 'inativo', 'motivo': 'Manifesto sem segmentos'}
        payload = b''
        init = re.search(r'#EXT-X-MAP:.*?URI="([^"]+)"', text)
        if init:
            payload += fetch(urllib.parse.urljoin(selected, init[1]))[0]
        # Ler dois segmentos consecutivos reduz falso negativo por início fora de keyframe.
        for seg in segment_urls[max(0, len(segment_urls)-3):max(1, len(segment_urls)-1)]:
            payload += fetch(seg)[0]
        if not payload:
            return {'status': 'inativo', 'motivo': 'Segmento vazio'}
        if not ffmpeg:
            return {'status': 'inconclusivo', 'motivo': 'Manifesto e segmento recebidos; FFmpeg ausente, vídeo não confirmado',
                    'url': publish_url, 'bytes': len(payload)}
        with tempfile.TemporaryDirectory(dir=workdir, prefix='video_') as td:
            sample = Path(td) / ('sample.mp4' if init else 'sample.ts')
            sample.write_bytes(payload)
            # Decodificação real, sem seek em transmissões ao vivo.
            cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-threads', '1', '-i', str(sample),
                   '-map', '0:v:0', '-frames:v', '1', '-vf', 'scale=32:18', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
            proc = subprocess.run(cmd, capture_output=True, timeout=35)
            if proc.returncode != 0 or len(proc.stdout) != 32*18*3:
                return {'status': 'inativo', 'motivo': 'Segmentos recebidos mas vídeo não decodificou',
                        'detalhe': proc.stderr.decode('utf-8', 'replace')[-500:], 'bytes': len(payload)}
        return {'status': 'ativo', 'motivo': 'Manifesto + segmentos + quadro de vídeo decodificado',
                'url': publish_url, 'bytes': len(payload), 'video_decodificado': True,
                'feed_direto': direct_feed(segment_urls)}
    except FetchError as e:
        uncertain = e.code in (0, 401, 403, 429, 451, 500, 502, 503, 504)
        return {'status': 'inconclusivo' if uncertain else 'inativo', 'motivo': str(e)}
    except subprocess.TimeoutExpired:
        return {'status': 'inconclusivo', 'motivo': 'Timeout na decodificação'}
    except Exception as e:
        return {'status': 'inconclusivo', 'motivo': type(e).__name__ + ': ' + str(e)}


def check_player(url, ffmpeg):
    """Abre o HLS pela URL, como um player, confirmando vídeo E áudio."""
    if not ffmpeg:
        return {'status': 'inconclusivo', 'motivo': 'FFmpeg ausente: reprodução pela URL não testada'}
    try:
        command = [ffmpeg, '-hide_banner', '-nostdin', '-loglevel', 'error',
                   '-rw_timeout', '15000000', '-user_agent', 'VLC/3.0.20 LibVLC/3.0.20',
                   '-threads', '1', '-i', url, '-map', '0:v:0', '-map', '0:a:0',
                   '-t', '3', '-threads', '1', '-f', 'null', '-', '-progress', 'pipe:1']
        proc = subprocess.run(command, capture_output=True, timeout=55)
        out = proc.stdout.decode('utf-8', 'replace')
        frames = [int(x) for x in re.findall(r'frame=(\d+)', out)]
        if proc.returncode == 0 and frames and max(frames) >= 2:
            return {'status': 'ativo', 'motivo': 'HLS aberto pela URL com User-Agent VLC; vídeo e áudio decodificados',
                    'quadros': max(frames), 'audio_confirmado': True, 'url': url}
        detail = proc.stderr.decode('utf-8', 'replace')[-800:]
        return {'status': 'inconclusivo', 'motivo': 'Não confirmou vídeo e áudio pela URL', 'detalhe': detail}
    except subprocess.TimeoutExpired:
        return {'status': 'inconclusivo', 'motivo': 'Timeout ao abrir HLS pela URL'}
    except Exception as e:
        return {'status': 'inconclusivo', 'motivo': str(e)}


def reconcile(old, found, results, country, complete=True, global_failure=False):
    state = copy.deepcopy(old)
    added, removed = [], []
    for cid, ch in found.items():
        was = state.get(cid, {})
        rec = {**was, **ch, 'pais_catalogo': country}
        rec.setdefault('falhas_consecutivas', 0)
        rec.setdefault('primeiro_encontro', datetime.now(timezone.utc).isoformat())
        r = results.get(cid, {'status': 'inconclusivo', 'motivo': 'Não testado'})
        rec['ultimo_teste'] = {k:v for k,v in r.items() if k != 'url'}
        rec['ultimo_encontro'] = datetime.now(timezone.utc).isoformat()
        if r['status'] == 'ativo':
            rec['url'] = r['url']
            rec['falhas_consecutivas'] = 0
            rec['publicado'] = True
            rec['ultima_confirmacao_video'] = rec['ultimo_encontro']
            if not was.get('publicado'):
                added.append(cid)
        elif r['status'] == 'inativo' and not global_failure:
            rec['falhas_consecutivas'] += 1
        # inconclusivo congela o contador e mantém URL anterior.
        if rec['falhas_consecutivas'] >= 6 and rec.get('publicado'):
            rec['publicado'] = False
            removed.append(cid)
        state[cid] = rec
    if complete and not global_failure:
        for cid in set(old) - set(found):
            rec = state[cid]
            # Mudança de país não permite eliminar catálogo gerado em outra região.
            if rec.get('pais_catalogo') != country:
                continue
            rec['falhas_consecutivas'] = rec.get('falhas_consecutivas', 0) + 1
            rec['ultimo_teste'] = {'status': 'inativo', 'motivo': 'Ausente após varredura completa'}
            if rec['falhas_consecutivas'] >= 6 and rec.get('publicado'):
                rec['publicado'] = False
                removed.append(cid)
    return state, added, removed


def clean(s):
    return re.sub(r'[\r\n\x00-\x1f"]', ' ', str(s)).strip()


def m3u(state, only_active=False):
    rows = []
    # Uma entrada em cada categoria original; um único contador por transmissão.
    for cid, ch in state.items():
        if not ch.get('publicado') or not ch.get('url'):
            continue
        if only_active and ch.get('ultimo_teste', {}).get('status') != 'ativo':
            continue
        for category in ch['categorias']:
            rows.append((category, ch['nome'], cid, ch))
    rows.sort(key=lambda r: (r[0].casefold(), r[1].casefold(), r[2]))
    lines = ['#EXTM3U', '#PLAYLIST:Runtime — Canais ao vivo', '#EXTSIZE:medium']
    for category, name, cid, ch in rows:
        lines += [f'#EXTINF:-1 tvg-id="runtime.{clean(cid)}" tvg-name="{clean(name)}" tvg-logo="{clean(ch.get("logo", ""))}" group-title="{clean(category)}",{clean(name)}',
                  '#EXTGRP:' + clean(category), ch['url']]
    return '\n'.join(lines) + '\n', len(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pais', default='BR', help='Catálogo regional; padrão BR')
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--altura', type=int, default=720)
    args = ap.parse_args()
    country = args.pais.upper()
    stamp = datetime.now(timezone.utc).isoformat()
    report = {'data_utc': stamp, 'pais_catalogo': country, 'tipo': 'Canais ao vivo; não inclui filmes VOD',
              'validacao': 'HLS, segmentos e abertura pela URL com User-Agent VLC, vídeo e áudio decodificados', 'status_execucao': 'iniciando'}
    try:
        old = read_json(ROOT / 'estado_canais.json', {})
        fallbacks = read_json(ROOT / 'fontes_alternativas.json', {})
        api = RuntimeAPI(country)
        found, orphan = api.discover()
        report['cobertura'] = api.audit
        report['objetos_sem_transmissao'] = orphan
        print(f'Canais encontrados no catálogo {country}: {len(found)}')
        ffmpeg = shutil.which('ffmpeg')
        if not ffmpeg:
            print('[AVISO] FFmpeg ausente: testes não podem confirmar vídeo; canais preservados.')
        results = {}
        wd = ROOT / '.cache'
        wd.mkdir(exist_ok=True)

        def work(item):
            cid, ch = item
            candidates = []
            problem = ''
            try:
                us, problem = api.stream_urls(ch)
                for u in us:
                    parsed = urllib.parse.urlsplit(u)
                    query = urllib.parse.parse_qs(parsed.query)
                    if parsed.hostname == 'stream.ads.ottera.tv' and parsed.path == '/playlist.m3u8' and query.get('network_id'):
                        # Entrada pública SSAI; preserva anúncios e é testada antes de publicar.
                        canonical = 'https://stream.ads.ottera.tv/playlist.m3u8?' + urllib.parse.urlencode({'network_id': query['network_id'][0]})
                        candidates.append((canonical, 'entrada_publica_ottera'))
                    candidates.append((u, 'player_runtime'))
            except Exception as e:
                problem = str(e)
            # URLs de emissoras/provedores públicos, com identificação e origem registradas.
            for entry in fallbacks.get(cid, []):
                candidates.append((entry['url'], entry.get('origem', 'alternativa_publica')))
            if old.get(cid, {}).get('url'):
                candidates.append((old[cid]['url'], 'url_anterior'))
            attempts = []
            seen = set()
            for url, origin in candidates:
                if url in seen:
                    continue
                seen.add(url)
                r = check_stream(url, ffmpeg, args.altura, wd)
                attempts.append({'origem': origin, 'status': r['status'], 'motivo': r['motivo']})
                if r['status'] == 'ativo':
                    feed = r.get('feed_direto', '')
                    if feed and urllib.parse.urlsplit(feed).hostname.endswith('.otteravision.com'):
                        direct_result = check_stream(feed, ffmpeg, args.altura, wd)
                        if direct_result['status'] == 'ativo':
                            player = check_player(feed, ffmpeg)
                            attempts.append({'origem': 'feed_direto_do_canal', 'status': player['status'], 'motivo': player['motivo']})
                            if player['status'] == 'ativo':
                                return cid, {**direct_result, **player, 'origem': 'feed_direto_do_canal', 'tentativas': attempts}
                    player = check_player(r['url'], ffmpeg)
                    attempts.append({'origem': origin + '_player_url', 'status': player['status'], 'motivo': player['motivo']})
                    if player['status'] == 'ativo':
                        return cid, {**r, **player, 'origem': origin, 'tentativas': attempts}
            if attempts:
                status = 'inconclusivo' if problem or any(a['status']=='inconclusivo' for a in attempts) else 'inativo'
                return cid, {'status': status, 'motivo': problem or 'Todas as URLs falharam', 'tentativas': attempts}
            return cid, {'status': 'inconclusivo', 'motivo': problem or 'HLS não disponibilizado pelo player'}

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(args.workers, 12))) as pool:
            for cid, r in pool.map(work, found.items()):
                results[cid] = r
                print(f'[{r["status"].upper()}] {found[cid]["nome"]}: {r["motivo"]}', flush=True)
        counts = {s: sum(r['status']==s for r in results.values()) for s in ['ativo','inativo','inconclusivo']}
        global_failure = counts['ativo'] == 0
        state, added, removed = reconcile(old, found, results, country, global_failure=global_failure)
        content, entries = m3u(state)
        active_content, active_entries = m3u(state, only_active=True)
        published = sum(bool(c.get('publicado') and c.get('url')) for c in state.values())
        report.update({'status_execucao': 'concluido' if not global_failure else 'sem_confirmacao_de_video',
                       'encontrados': len(found), 'testes': counts, 'canais_na_lista': published,
                       'entradas_m3u': entries, 'entradas_confirmadas': active_entries,
                       'novos_publicados': added, 'removidos_apos_6_falhas': removed,
                       'contadores_congelados_por_falha_global': global_failure,
                       'canais': [{'id':cid, **ch, 'teste': {k:v for k,v in results[cid].items() if k!='url'},
                                  'falhas_consecutivas': state[cid]['falhas_consecutivas'],
                                  'publicado': state[cid].get('publicado', False)} for cid,ch in found.items()]})
        if published:
            save_json(ROOT / 'estado_canais.json', state)
            atomic_text(ROOT / 'lista.m3u', content)
            atomic_text(ROOT / 'lista_confirmada.m3u', active_content)
        else:
            # Nunca sobrescreve a lista principal com cabeçalho vazio.
            save_json(ROOT / 'estado_canais.json', state)
            report['aviso'] = 'Nenhum canal publicável; lista.m3u anterior não foi sobrescrita.'
        save_json(ROOT / 'catalogo_canais.json', found)
        save_json(ROOT / 'relatorio.json', report)
        print(f'Resultado: {published} canais na lista; testes: {counts}; {entries} entradas por categoria.')
        return 0 if not global_failure else 2
    except Exception as e:
        report.update({'status_execucao': 'erro_coleta_lista_preservada', 'erro': type(e).__name__ + ': ' + str(e),
                       'contadores_preservados': True})
        save_json(ROOT / 'relatorio.json', report)
        print('[ERRO] Coleta falhou, lista e contadores anteriores preservados:', e, file=sys.stderr)
        return 2

if __name__ == '__main__':
    sys.exit(main())
