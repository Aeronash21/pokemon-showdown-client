#!/usr/bin/env python3
"""
Renders PokéRogue's Pokémon sprites, Pokémon icons and item icons for this client, straight from
a checkout of PokéRogue's assets (https://github.com/pagefaultgames/pokerogue-assets). Run by
build-tools/build-pokerogue-sprites, which works out which Showdown Pokémon / item each image is
and writes the index the client reads; see there.

Battle sprites are drawn the way PokéRogue draws them (its src/data/pokemon-species.ts getSpriteId,
src/asset-requests.ts pokemonAtlasAsset and src/sprites/variant.ts), with its "Experimental" sprite
set (as its Display setting "Sprite Set: Experimental"; --consistent: its default "Consistent" set):
 - normal: images/pokemon/[back/][female/]<key>
 - shiny, Rare, Epic (PokéRogue's variants 0, 1, 2): from variant/_masterlist.json (with
   _exp_masterlist.json's entries on top, for the Experimental set), for each:
     2 = its own sprite sheet, variant/[back/][female/]<key>_<1-3>
     1 = the normal sprite with the colours in variant/[back/][female/]<key>.json swapped
     0 (or no entry) = no such variant; the plain shiny is images/pokemon/[back/]shiny/[female/]<key>
 - Experimental set: a sprite exp-sprites.json lists comes from the same path with exp/ after
   images/pokemon/ (variant/exp/ for variants), and so do its variant colours
Each one is saved as an animated WebP, with every frame of PokéRogue's animation at its speed
(10 frames a second), cropped to the space the animation uses.

Usage: render-pokerogue-sprites.py [--consistent] ASSETS_DIR JOBS_JSON OUT_DIR  (prints the results as JSON)
"""
import json
import os
import re
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

FRAME_MS = 100  # PokéRogue plays Pokémon animations at 10 frames a second
TIERS = ['normal', 'shiny', 'rare', 'epic']
ICON_W, ICON_H = 40, 30
ITEM_SIZE = 24
SHEET_COLUMNS = 16

assets = out_dir = masterlist = None
exp_sprites = set()


def merge(main, extra):
	"""PokéRogue's deepMergeSpriteData: the Experimental set's variant entries replace the others."""
	for key, value in extra.items():
		if isinstance(value, dict):
			merge(main.setdefault(key, {}), value)
		else:
			main[key] = value


def init(assets_dir, out, experimental=True):
	global assets, out_dir, masterlist, exp_sprites
	assets = os.path.join(assets_dir, 'images', 'pokemon')
	out_dir = out
	with open(os.path.join(assets, 'variant', '_masterlist.json')) as f:
		masterlist = json.load(f)
	exp_sprites = set()
	if experimental:
		with open(os.path.join(assets, 'variant', '_exp_masterlist.json')) as f:
			merge(masterlist, json.load(f))
		with open(os.path.join(assets_dir, 'exp-sprites.json')) as f:
			exp_sprites = set(json.load(f))


def has_exp(key, shiny=False, back=False, female=False):
	"""PokéRogue's hasExpSprite (src/sprites/sprite-utils.ts): "445sb-mega" = shiny back Mega Garchomp"""
	match = re.match(r'^(\d+)(-.*)?$', key)
	if not match:
		return False
	name = match.group(1) + ('s' if shiny else '') + ('b' if back else '') + ('f' if female else '') + (match.group(2) or '')
	return name in exp_sprites


def load_sheet(path, exp):
	"""A sprite sheet at images/pokemon/<path> (variant sheets: variant/<path>), from exp/ if exp."""
	if exp:
		variant = path.startswith('variant' + os.sep)
		rest = path[len('variant' + os.sep):] if variant else path
		frames = load_frames(os.path.join(assets, 'variant' if variant else '', 'exp', rest))
		if frames:
			return frames
	return load_frames(os.path.join(assets, path))


# ---------------------------------------------------------------------------
# Sprite sheets

def load_frames(base):
	"""Every frame of the animation in <base>.png / <base>.json, each on its full canvas."""
	png, js = base + '.png', base + '.json'
	if not os.path.exists(png):
		return None
	sheet = Image.open(png).convert('RGBA')
	if not os.path.exists(js):
		return [sheet]  # a single picture (the substitute doll)
	with open(js) as f:
		data = json.load(f)
	texture = data['textures'][0] if 'textures' in data else data
	frames = texture['frames']
	if isinstance(frames, dict):
		frames = [dict(filename=name, **frame) for name, frame in frames.items()]
	frames = sorted(frames, key=lambda frame: frame['filename'])
	# Placed the way Phaser (PokéRogue's engine) draws them: a trimmed frame sits at its
	# spriteSourceSize in a sourceSize box; an untrimmed frame is just its frame (Phaser ignores its
	# spriteSourceSize and sourceSize, which some sheets get wrong, like Houndstone's: its frame
	# is bigger than its sourceSize). PokéRogue anchors Pokémon at their bottom centre.
	places = []
	for frame in frames:
		w, h = frame['frame']['w'], frame['frame']['h']
		if frame.get('trimmed'):
			box_w, box_h = frame['sourceSize']['w'], frame['sourceSize']['h']
			dx, dy = frame['spriteSourceSize']['x'], frame['spriteSourceSize']['y']
		else:
			box_w, box_h, dx, dy = w, h, 0, 0
		places.append((dx - box_w // 2, dy - box_h, w, h))
	left = min(place[0] for place in places)
	top = min(place[1] for place in places)
	width = max(place[0] + place[2] for place in places) - left
	height = max(place[1] + place[3] for place in places) - top
	out = []
	for frame, (px, py, w, h) in zip(frames, places):
		x, y = frame['frame']['x'], frame['frame']['y']
		if frame.get('rotated'):
			piece = sheet.crop((x, y, x + h, y + w)).transpose(Image.ROTATE_90)
		else:
			piece = sheet.crop((x, y, x + w, y + h))
		canvas = Image.new('RGBA', (width, height), (0, 0, 0, 0))
		canvas.paste(piece, (px - left, py - top))
		out.append(canvas)
	return out


def recolor(frames, colors):
	"""PokéRogue's variant shader: swaps exact colours (src/render-nodes/glsl/sprite-frag-shader.frag)."""
	if not colors:
		return frames
	pairs = [(int(src, 16), int(dst[:6], 16)) for src, dst in colors.items()]
	out = []
	for frame in frames:
		arr = np.array(frame)
		rgb = (arr[..., 0].astype(np.int32) << 16) | (arr[..., 1].astype(np.int32) << 8) | arr[..., 2]
		visible = arr[..., 3] > 0
		new = arr.copy()
		for src, dst in pairs:
			mask = visible & (rgb == src)
			new[mask, 0], new[mask, 1], new[mask, 2] = dst >> 16, (dst >> 8) & 255, dst & 255
		out.append(Image.fromarray(new))
	return out


def variant_set(key, back, female):
	node = masterlist
	for part in (['back'] if back else []) + (['female'] if female else []) + [key]:
		node = node.get(part) if isinstance(node, dict) else None
	return node if isinstance(node, list) else None


def tier_frames(key, tier, back, female):
	"""The frames of one sprite (tier: 0 normal, 1 shiny, 2 Rare, 3 Epic), or None."""
	sub = os.path.join('back' if back else '', 'female' if female else '')
	normal = os.path.join(sub, key)
	normal_exp = has_exp(key, False, back, female)
	if tier == 0:
		return load_sheet(normal, normal_exp)
	variant = tier - 1
	variants = variant_set(key, back, female)
	if not variants or not variants[variant]:
		if tier > 1:
			return None
		shiny = os.path.join('back' if back else '', 'shiny', 'female' if female else '', key)
		return load_sheet(shiny, has_exp(key, True, back, female))
	if variants[variant] == 2:
		# (its own sheet: PokéRogue checks the Experimental set for its name without "shiny")
		return load_sheet(os.path.join('variant', sub, f'{key}_{variant + 1}'), normal_exp)
	colors = None
	for exp in ([True, False] if normal_exp else [False]):
		colors_file = os.path.join(assets, 'variant', 'exp' if exp else '', sub, key + '.json')
		if os.path.exists(colors_file):
			with open(colors_file) as f:
				colors = json.load(f).get(str(variant), {})
			break
	frames = load_sheet(normal, normal_exp)
	return frames and recolor(frames, colors or {})


def save_animation(frames, path, mirror=False):
	"""Crops to the space the animation uses and saves it; returns [width, height]."""
	box = None
	for frame in frames:
		b = frame.getchannel('A').getbbox()
		if b:
			box = b if not box else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
	if not box:
		return None
	frames = [frame.crop(box) for frame in frames]
	if mirror:
		frames = [frame.transpose(Image.FLIP_LEFT_RIGHT) for frame in frames]
	# merge repeated frames into longer ones
	pictures, durations = [], []
	last = None
	for frame in frames:
		data = frame.tobytes()
		if data == last:
			durations[-1] += FRAME_MS
		else:
			pictures.append(frame)
			durations.append(FRAME_MS)
			last = data
	os.makedirs(os.path.dirname(path), exist_ok=True)
	if len(pictures) == 1:
		pictures[0].save(path, 'WEBP', lossless=True, quality=100, method=6)
	else:
		pictures[0].save(path, 'WEBP', save_all=True, append_images=pictures[1:], duration=durations,
			loop=0, lossless=True, quality=100, method=4, minimize_size=True)
	return list(pictures[0].size)


def render_pokemon(job):
	"""job: {key, id, female, backFromFront?}; returns {id, sizes: {tier[f]: [fw, fh, bw, bh]}, missing}"""
	key, sid, female = job['key'], job['id'], job.get('female', False)
	name = sid + ('-f' if female else '') + '.webp'
	sizes, missing = {}, []
	for tier in range(4):
		front = tier_frames(key, tier, False, female)
		if front is None:
			if tier < 2:
				missing.append(f'{TIERS[tier]} front')
			continue
		back = tier_frames(key, tier, True, female)
		mirror = False
		if back is None:
			missing.append(f'{TIERS[tier]} back')
			back, mirror = front, True
		fsize = save_animation(front, os.path.join(out_dir, TIERS[tier], name))
		bsize = save_animation(back, os.path.join(out_dir, TIERS[tier] + '-back', name), mirror)
		if fsize and bsize:
			sizes[str(tier) + ('f' if female else '')] = fsize + bsize
	return {'id': sid, 'key': key, 'female': female, 'sizes': sizes, 'missing': missing}


# ---------------------------------------------------------------------------
# Icon sheets

def icon_sheet(icons, path):
	"""icons: [[file, ...]] in sheet order; 40x30 each, SHEET_COLUMNS to a row."""
	rows = (len(icons) + SHEET_COLUMNS - 1) // SHEET_COLUMNS
	sheet = Image.new('RGBA', (SHEET_COLUMNS * ICON_W, rows * ICON_H), (0, 0, 0, 0))
	for i, file in enumerate(icons):
		icon = Image.open(file).convert('RGBA')
		if icon.size != (ICON_W, ICON_H):
			icon = icon.crop((0, 0, ICON_W, ICON_H))
		sheet.paste(icon, ((i % SHEET_COLUMNS) * ICON_W, (i // SHEET_COLUMNS) * ICON_H))
	sheet.save(path, 'PNG')


def item_sheet(items, path):
	"""items: [file] in sheet order. PokéRogue draws items on 32x32: the picture is centred on
	Showdown's 24x24 (shrunk to fit if it's bigger)."""
	rows = (len(items) + SHEET_COLUMNS - 1) // SHEET_COLUMNS
	sheet = Image.new('RGBA', (SHEET_COLUMNS * ITEM_SIZE, rows * ITEM_SIZE), (0, 0, 0, 0))
	shrunk = 0
	for i, file in enumerate(items):
		item = Image.open(file).convert('RGBA')
		box = item.getchannel('A').getbbox()
		if box:
			item = item.crop(box)
		if item.width > ITEM_SIZE or item.height > ITEM_SIZE:
			scale = ITEM_SIZE / max(item.width, item.height)
			item = item.resize((max(1, round(item.width * scale)), max(1, round(item.height * scale))), Image.LANCZOS)
			shrunk += 1
		x = (i % SHEET_COLUMNS) * ITEM_SIZE + (ITEM_SIZE - item.width) // 2
		y = (i // SHEET_COLUMNS) * ITEM_SIZE + (ITEM_SIZE - item.height) // 2
		sheet.alpha_composite(item, (x, y))
	sheet.save(path, 'PNG')
	return shrunk


def main():
	args = [arg for arg in sys.argv[1:] if arg != '--consistent']
	experimental = '--consistent' not in sys.argv
	assets_dir, jobs_file, out = args[:3]
	with open(jobs_file) as f:
		jobs = json.load(f)
	init(assets_dir, out, experimental)
	with Pool(os.cpu_count() or 2, initializer=init, initargs=(assets_dir, out, experimental)) as pool:
		results = pool.map(render_pokemon, jobs['pokemon'], chunksize=4)
	icon_sheet(jobs['icons'], os.path.join(out, 'icons.png'))
	shrunk = item_sheet(jobs['items'], os.path.join(out, 'items.png'))
	json.dump({'pokemon': results, 'itemsShrunk': shrunk}, sys.stdout)


if __name__ == '__main__':
	main()
