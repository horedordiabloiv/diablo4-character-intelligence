function panels(C, D, container, changed, trace, notice) {
    let RESULT = null,
        dirty = false,
        page = 'Equipment',
        selectedNode = null,
        boardMode = 'All boards',
        selectedSlot = Object.keys(C.slots)[0]
    const views = {
        'Equipment': equipment,
        'Skills': skills,
        'Paragon': paragon,
        'Conditions': conditions,
        'Scenario inputs': scenarioInputs
    }

    function render() {
        container.replaceChildren()
        const bar = append(container, 'nav')
        for (const key of Object.keys(views)) {
            const b = btn(key, () => {
                page = key;
                render()
            })
            b.setAttribute('aria-selected', key === page)
            bar.append(b)
        }
        const points = RESULT?.points
        if (points) append(container, 'p', 'Skills ' + points.skill_spent + ' / ' + points.skill_budget + ' · Paragon ' + points.paragon_spent_candidate + ' / ' + points.paragon_budget)
        views[page](container)
    }

    function change(redraw = true) {
        RESULT = null;
        changed();
        if (redraw) render()
    }

    function slotFor(ref) {
        return Object.keys(D.assignments).find(k => {
            const id = D.assignments[k];
            return id && (ref.startsWith(id + '.') || ref.startsWith(id + ':'))
        })
    }
    const $ = id => document.getElementById(id),
        el = (t, txt) => {
            let n = document.createElement(t);
            if (txt !== undefined) n.textContent = txt;
            return n
        },
        clear = n => n.replaceChildren(),
        append = (n, t, txt) => {
            let e = el(t, txt);
            n.append(e);
            return e
        };
    const numberText = x => typeof x === 'object' ? JSON.stringify(x) : String(x)
    const fmt = x => x == null ? 'Held' : typeof x === 'object' ? numberText(x) : Number.isFinite(Number(x)) ? Number(x).toLocaleString(undefined, {
        maximumFractionDigits: 5
    }) : String(x);

    function btn(t, fn, cls) {
        let b = el('button', t);
        b.onclick = () => {
            if (container.querySelector('input:invalid')) return notice('Correct the invalid numeric input first.')
            fn()
        };
        if (cls) b.className = cls;
        return b
    }

    function select(options, value, onchange) {
        let s = el('select');
        for (let [v, t] of options) {
            let o = el('option', t);
            o.value = v;
            if (String(v) === String(value ?? '')) o.selected = true;
            s.append(o)
        }
        s.onchange = () => onchange(s.value);
        return s
    }

    function numeric(input) {
        const text = input.value
        if (input.validity.badInput) throw Error()
        if (text === '') return null
        const n = Number(text)
        if (!Number.isFinite(n) || text.length > 100 ||
                (n === 0 && /[1-9]/.test(text.split(/[eE]/)[0]))) throw Error()
        if (n !== 0 && (Math.abs(n) < 1e-100 || Math.abs(n) >= 1e41)) throw Error()
        if (input.step === '1') {
            if (!/^-?[0-9]+$/.test(text) || !Number.isSafeInteger(n)) throw Error()
            return n
        }
        // Parse the original digits. Number is only used to reject values
        // outside the control's domain, never to serialize a decimal edit.
        const token = text.replace(/^(-?)\./, (_, sign) => sign + '0.')
        return inputs(token)
    }

    function num(value, change, min = 0, max = 1000000, step = 'any') {
        let e = el('input');
        e.type = 'number';
        e.min = numberText(min);
        e.max = numberText(max);
        e.step = step;
        e.value = value == null ? '' : numberText(value);
        e.oninput = () => {
            e.setCustomValidity('')
            try {
                numeric(e)
            } catch {
                e.setCustomValidity('Enter a representable JSON number.')
            }
            if (!e.validity.valid) {
                changed()
                notice('Correct the invalid numeric input before continuing.')
            }
        }
        e.onchange = () => {
            e.oninput()
            if (e.validity.valid) change(numeric(e))
        }
        return e
    }

    function field(n, label, input) {
        let l = append(n, 'label', label);
        l.className = 'field';
        l.append(input);
        return l
    }

    function panel(n, title) {
        let p = append(n, 'section');
        p.className = 'panel';
        append(p, 'h2', title);
        return p
    }

    function table(n, headers, rows) {
        let w = append(n, 'div');
        w.className = 'tablewrap';
        let t = append(w, 'table'),
            h = append(t, 'thead'),
            hr = append(h, 'tr');
        headers.forEach(s => append(hr, 'th', s));
        let body = append(t, 'tbody');
        for (let row of rows) {
            let r = append(body, 'tr');
            for (let x of row) {
                let td = append(r, 'td');
                if (x instanceof Node) td.append(x);
                else td.textContent = x ?? ''
            }
        }
        return t
    }

    function titleName(k) {
        return String(k || '').replace(/\bWW\b/g, 'Whirlwind').replace(/\bCSD\b/g, 'Critical Strike Damage').replace(/\bDR\b/g, 'Damage Reduction').replace(/\bDPS\b/g, 'Damage per Second (DPS)')
    }

    function human(k) {
        return String(k || '').replaceAll('_', ' ').replaceAll('-', ' ')
    }

    function itemName(slot, config = D) {
        let id = config?.assignments?.[slot],
            i = C.items[id] || config?.equipment?.[id];
        return i ? i.name + ' (' + C.slots[slot] + ')' : C.slots[slot] || slot
    }

    function inspectItem(slot) {
        selectedSlot = slot;
        page = 'Equipment';
        render()
    }

    function outputsFor(ref) {
        let token = String(ref);
        return Object.entries(RESULT.outputs).filter(([k, o]) => o.source_refs.some(x => x === token || x.includes(token) || JSON.stringify(RESULT.sources[x]?.evidence || {}).includes(token))).map(([k]) => k)
    }

    function clearOverrides(slot) {
        let id = D.assignments[slot];
        for (let [k, v] of Object.entries(C.overridable))
            if (v.item === id) delete D.gear_overrides[k]
    }

    function equipment(n) {
        let wrap = append(n, 'div');
        wrap.className = 'two';
        let p = panel(wrap, 'Equipment slots');
        let detail = panel(wrap, 'Inspect or add item');
        let pool = {
            ...C.items,
            ...D.equipment
        };
        for (let [slot, type] of Object.entries(C.slots)) {
            let row = append(p, 'div');
            row.className = 'equip';
            append(row, 'span', type + ' · ' + slot);
            let opts = [
                ['', 'Empty'], ...Object.values(pool).filter(i => i.slot === type).map(i => [i.id, i.name + (i.id.startsWith('custom-') ? ' (experimental)' : '')])
            ];
            row.append(select(opts, D.assignments[slot], v => {
                clearOverrides(slot);
                D.assignments[slot] = v || null;
                selectedSlot = slot;
                change()
            }), btn('Inspect', () => {
                selectedSlot = slot;
                render()
            }));
        }
        let item = pool[D.assignments[selectedSlot]];
        if (item) {
            append(detail, 'h3', item.name);
            append(detail, 'p', item.classification || 'User-entered experimental item');
            for (let r of item.rows || []) append(detail, 'div', r.text).className = 'trace';
            let evItem = RESULT && D.assignments[selectedSlot];
            if (evItem === item.id) {
                let grants = RESULT.skill_ranks.flatMap(x => x.item_grants.filter(z => slotFor(z[0]) === selectedSlot).map(z => [btn(x.name, () => {
                    page = 'Skills';
                    render()
                }), '+' + z[1], z[0]]));
                if (grants.length) {
                    append(detail, 'h3', 'Skill ranks granted');
                    table(detail, ['Skill', 'Grant', 'Evidence'], grants)
                }
                let effects = RESULT.contributions.filter(x => x.system === 'equipment' && x.owner === selectedSlot);
                append(detail, 'h3', 'Calculated contributions and effects');
                table(detail, ['Contribution', 'Amount', 'Status', 'Affected calculations'], effects.map(x => {
                    let ks = outputsFor(x.id.replace(/^equipment:/, '')),
                        links = el('div');
                    for (let k of ks.slice(0, 3)) links.append(btn(titleName(k), () => trace(k)));
                    if (ks.length > 3) links.append(btn('See all ' + ks.length, () => {
                        trace(ks[0])
                    }));
                    return [human(x.stat), fmt(x.value), x.status, links]
                }))
            } else append(detail, 'p', 'Recalculate to see this item’s current grant and contribution paths.');
            if (item.affixes) table(detail, ['Affix', 'Value'], item.affixes.map(a => [a.stat + ' [' + a.unit + ']', fmt(a.value)]));
            let ov = Object.entries(C.overridable).filter(([k, v]) => v.item === item.id);
            if (ov.length) {
                append(detail, 'h3', 'Experimental final affix values');
                append(detail, 'p', 'Enter the final displayed amount after a hypothetical enhancement; no upgrade formula or legal roll is inferred. Blank restores the captured value.');
                for (let [k, v] of ov) field(detail, v.stat + ' (' + v.unit + ', captured ' + numberText(v.value) + ')', num(D.gear_overrides[k] ?? null, x => {
                    if (x === null) delete D.gear_overrides[k];
                    else D.gear_overrides[k] = x;
                    change()
                }));
                detail.append(btn('Clear this item’s overrides', () => {
                    clearOverrides(selectedSlot);
                    change()
                }))
            }
        }
        let form = append(detail, 'div');
        append(form, 'h3', 'Add a manual experimental item');
        let slotSel = select(Object.entries(C.slots).map(([k, v]) => [k, k + ' · ' + v]), selectedSlot, () => {});
        field(form, 'Destination slot', slotSel);
        let name = el('input');
        name.placeholder = 'Item name';
        field(form, 'Name', name);
        let aff = append(form, 'div');
        let affRows = [];

        function addAff() {
            let d = append(aff, 'div');
            d.className = 'bar';
            let st = select(C.affixes.map(([a, u]) => [a + '|' + u, a + ' · ' + u]), 'strength|points', () => {}),
                v = num(0, () => {});
            let obj = {
                st,
                v
            };
            affRows.push(obj);
            d.append(st, v, btn('Remove', () => {
                affRows = affRows.filter(a => a !== obj);
                d.remove()
            }))
        }
        addAff();
        form.append(btn('Add affix', addAff));
        let cardInputs = append(form, 'div');
        cardInputs.className = 'bar';
        let low = num(null, () => {}),
            hi = num(null, () => {}),
            aps = num(null, () => {}, .01, 10, .01);
        field(cardInputs, 'Weapon low', low);
        field(cardInputs, 'High', hi);
        field(cardInputs, 'APS', aps);
        let rankSel = select([
            ['', 'No explicit skill grant'], ...Object.entries(C.skills).map(([k, v]) => [k, v.name])
        ], '', () => {});
        let rank = num(0, () => {}, 0, 100, 1);
        field(form, 'Optional explicit skill rank grant', rankSel);
        form.append(rank);
        let setChoice = select([
                ['', 'No set membership'], ...C.set_names.map(x => [x, x])
            ], '', () => {}),
            capacity = num(null, () => {}, 0, 5, 1);
        field(form, 'Optional charm set membership', setChoice);
        field(form, 'Optional Seal capacity hypothesis', capacity);
        form.append(btn('Create and equip experimental item', () => {
            let id = 'custom-' + Date.now(),
                slot = slotSel.value;
            if (!name.value.trim()) {
                notice('Enter item name.');
                return
            }
            let i = {
                id,
                name: name.value.trim(),
                slot: C.slots[slot],
                affixes: affRows.map(a => {
                    let [stat, unit] = a.st.value.split('|');
                    return {
                        stat,
                        unit,
                        value: numeric(a.v)
                    }
                })
            };
            if (low.value || hi.value || aps.value) i.weapon_card = {
                low: numeric(low),
                high: numeric(hi),
                aps: numeric(aps)
            };
            if (rankSel.value) i.ranks = {
                [rankSel.value]: numeric(rank)
            };
            if (setChoice.value) i.set_name = setChoice.value;
            if (capacity.value !== '') i.charm_capacity = numeric(capacity);
            clearOverrides(slot);
            D.equipment[id] = i;
            D.assignments[slot] = id;
            selectedSlot = slot;
            change()
        }, 'primary'));
        append(detail, 'p', 'Manual affix values are assumptions, not a legal-roll or item-generation guarantee. Unique/aspect text not yet supported in custom items.')
    }

    function skills(n) {
        let p = panel(n, 'Purchased skill allocations');
        field(p, 'Whirlwind weapon assignment', weaponSelect());
        field(p, 'Technique', techniqueSelect());
        append(p, 'p', 'The selected point budget and archived modifier counts are candidate accounting. Explicit choices use reference node IDs, rank limits and exclusive groups. Unknown captured modifier identities are not guessed.');
        let add = select([
            ['', 'Choose another skill'], ...Object.entries(C.skills).filter(([k]) => !(k in D.skills)).map(([k, v]) => [k, v.name])
        ], '', v => {});
        p.append(add, btn('Add skill', () => {
            if (add.value) {
                D.skills[add.value] = {
                    rank: 1,
                    legacy_modifiers: 0,
                    mods: {}
                };
                change()
            }
        }));
        for (let [k, s] of Object.entries(D.skills)) {
            let d = append(p, 'div');
            d.className = 'skill';
            let bar = append(d, 'div');
            bar.className = 'bar';
            append(bar, 'strong', C.skills[k].name + ' · required level ' + C.skills[k].level);
            let rank = num(s.rank, v => {
                s.rank = v ?? 0;
                if (s.rank === 0) {
                    s.legacy_modifiers = 0;
                    s.mods = {}
                };
                change()
            }, 0, C.skills[k].max, 1);
            bar.append(rank, btn('Remove allocation', () => {
                delete D.skills[k];
                change()
            }));
            if (s.legacy_modifiers) {
                append(d, 'p', s.legacy_modifiers + ' archived selected modifiers, exact source IDs unresolved.');
                d.append(btn('Replace with explicit modifiers', () => {
                    s.legacy_modifiers = 0;
                    change()
                }))
            } else {
                let mods = append(d, 'div');
                mods.className = 'bar';
                for (let m of C.skills[k].mods) {
                    let lab = append(mods, 'label', m.reward.split('_').at(-1) + ' (group ' + m.exclusive_group + ', level ' + m.level_required + ')');
                    lab.append(num(s.mods[m.id] || 0, v => {
                        if (v) s.mods[m.id] = v;
                        else delete s.mods[m.id];
                        change()
                    }, 0, m.max_rank, 1))
                }
            }
            let known = RESULT?.skill_ranks.find(x => x.skill === k);
            if (known) {
                append(d, 'p', (dirty ? 'Last calculation: ' : '') + 'Effective rank ' + known.effective_candidate + ' = ' + known.purchased + ' purchased + ' + known.item_grants.reduce((sum, z) => sum + z[1], 0) + ' granted');
                if (known.item_grants.length) table(d, ['Grant source', 'Ranks', 'Evidence'], known.item_grants.map(z => [btn(itemName(slotFor(z[0])), () => inspectItem(slotFor(z[0]))), '+' + z[1], z[0]]));
                let related = outputsFor('purchased/' + known.name);
                for (let label of related.slice(0, 8)) d.append(btn(titleName(label), () => trace(label)))
            }
        }
    }

    function weaponSelect() {
        return select([
            ['', 'Unknown'], ...C.weapons, ['dual', 'Dual wield']
        ], D.class_config.weapon, v => {
            D.class_config.weapon = v || null;
            change()
        })
    }

    function techniqueSelect() {
        return select([
            ['', 'Unknown'], ...C.class.expertise.map(x => [x.item, x.item])
        ], D.class_config.technique, v => {
            D.class_config.technique = v || null;
            change()
        })
    }
    const NS = 'http://www.w3.org/2000/svg',
        svg = (t, a = {}) => {
            let e = document.createElementNS(NS, t);
            Object.entries(a).forEach(([k, v]) => e.setAttribute(k, v));
            return e
        };

    function fixedNodes() {
        return new Set([C.root, ...D.attachments.links.flat()])
    }

    function geometry() {
        let b = {},
            all = {};
        for (let board of D.attachments.order) {
            b[board] = {
                origin: null,
                nodes: C.boards[board].nodes.map(n => {
                    let x = n.x,
                        y = n.y;
                    for (let i = 0; i < D.attachments.rotations[board]; i++) {
                        [x, y] = [20 - y, x]
                    }
                    let z = {
                        ...n,
                        board,
                        xy: [x, y]
                    };
                    all[n.reference_id] = z;
                    return z
                })
            }
        }
        b.Starter.origin = [0, 0];
        for (let i = 0; i < D.attachments.order.length; i++)
            for (let p of D.attachments.links)
                for (let [f, t] of [p, [p[1], p[0]]]) {
                    let a = all[f],
                        z = all[t];
                    if (!a || !z) continue;
                    let u = b[a.board],
                        v = b[z.board];
                    if (u.origin && !v.origin) {
                        let [x, y] = a.xy, dir = [x === 0 ? -1 : x === 20 ? 1 : 0, y === 0 ? -1 : y === 20 ? 1 : 0];
                        v.origin = [u.origin[0] + x - z.xy[0] + 4 * dir[0], u.origin[1] + y - z.xy[1] + 4 * dir[1]]
                    }
                }
        let fallback = 0;
        for (let x of Object.values(b))
            if (!x.origin) x.origin = [24 * (++fallback), 48];
        return {
            b,
            all
        }
    }

    function attachments(n) {
        let p = panel(n, 'Board attachments and order');
        append(p, 'p', 'Only the supplied boards are available. Detach a leaf, then attach a free gate to a free gate on an earlier board. The server checks facing orientations, overlap, routes, budget and order. Stage a route before recalculating.');
        let a = D.attachments;
        let fixed = fixedNodes();
        for (let [i, b] of a.order.entries()) {
            let d = append(p, 'div');
            d.className = 'bar';
            append(d, 'strong', (i + 1) + '. ' + b);
            field(d, 'Rotation (quarter turns)', num(a.rotations[b], v => {
                a.rotations[b] = v ?? 0;
                change()
            }, 0, 3, 1));
            if (i > 1) d.append(btn('Move earlier', () => {
                [a.order[i - 1], a.order[i]] = [a.order[i], a.order[i - 1]];
                change()
            }));
            let childCount = a.links.filter(x => x.some(y => y.split(':')[0] === b)).length;
            if (b !== 'Starter' && childCount === 1) d.append(btn('Detach leaf', () => {
                let link = a.links.find(x => x.some(y => y.split(':')[0] === b));
                a.links = a.links.filter(x => x !== link);
                a.order = a.order.filter(x => x !== b);
                D.paragon = D.paragon.filter(x => !x.startsWith(b + ':'));
                D.glyphs[b] = null;
                selectedNode = null;
                boardMode = 'All boards';
                change()
            }))
        }
        table(p, ['Gate 1', 'Gate 2'], a.links);
        let detached = Object.keys(C.boards).filter(x => !a.order.includes(x));
        if (detached.length) {
            let dst = select(detached.map(x => [x, x]), detached[0], () => change(false));
            let parentGates = a.order.flatMap(b => C.boards[b].nodes.filter(x => x.class === 'gate' && !fixed.has(x.reference_id)).map(x => x.reference_id));
            let par = select(parentGates.map(x => [x, x]), parentGates[0], () => {});
            let dest = select(C.boards[detached[0]].nodes.filter(x => x.class === 'gate').map(x => [x.reference_id, x.reference_id]), '', () => {});
            dst.onchange = () => {
                clear(dest);
                for (let x of C.boards[dst.value].nodes.filter(x => x.class === 'gate')) {
                    let o = el('option', x.reference_id);
                    o.value = x.reference_id;
                    dest.append(o)
                }
            };
            let rot = num(a.rotations[detached[0]], () => {}, 0, 3, 1);
            field(p, 'Detached board', dst);
            field(p, 'Parent gate', par);
            field(p, 'Child gate', dest);
            field(p, 'Child rotation', rot);
            p.append(btn('Stage new attachment', () => {
                if (!par.value || !dest.value || !dst.value) return;
                a.order.push(dst.value);
                a.links.push([par.value, dest.value]);
                a.rotations[dst.value] = numeric(rot);
                for (let id of [par.value, dest.value])
                    if (!D.paragon.includes(id)) D.paragon.push(id);
                boardMode = 'All boards';
                change()
            }))
        }
    }

    function paragon(n) {
        field(n, 'Available Paragon points', num(D.point_budget, v => {
            D.point_budget = v;
            change()
        }, 0, D.paragon_limit, 1));
        attachments(n);
        let p = panel(n, 'Paragon allocation · experimental topology');
        append(p, 'p', 'Select nodes to buy or remove them in the draft. The engine checks connectivity, candidate point budget, glyph socket ownership and duplicate glyphs. Changes are experimental.');
        let toolbar = append(p, 'div');
        toolbar.className = 'bar';
        toolbar.append(select([
            ['All boards', 'All boards'], ...D.attachments.order.map(x => [x, x])
        ], boardMode, v => {
            boardMode = v;
            render()
        }));
        let wrap = append(p, 'div');
        wrap.className = 'two';
        let mapbox = append(wrap, 'div');
        mapbox.className = 'map';
        let info = append(wrap, 'div');
        let {
            b,
            all
        } = geometry(), chosen = new Set(D.paragon), boards = boardMode === 'All boards' || !b[boardMode] ? Object.keys(b) : [boardMode], mini = boards.length === 1;
        let origins = boards.map(k => mini ? [0, 0] : b[k].origin);
        let minx = Math.min(...origins.map(x => x[0])) - 2,
            miny = Math.min(...origins.map(x => x[1])) - 3,
            maxx = Math.max(...origins.map(x => x[0])) + 22,
            maxy = Math.max(...origins.map(x => x[1])) + 22;
        let map = svg('svg', {
            viewBox: [minx, miny, maxx - minx, maxy - miny].join(' '),
            role: 'group',
            'aria-label': 'Interactive reconstructed board map'
        });
        if (mini) map.style.minWidth = '0';
        mapbox.append(map);
        if (!mini)
            for (let pair of D.attachments.links) {
                let [a, z] = pair.map(k => all[k]);
                let u = b[a.board].origin,
                    v = b[z.board].origin;
                map.append(svg('line', {
                    x1: u[0] + a.xy[0],
                    y1: u[1] + a.xy[1],
                    x2: v[0] + z.xy[0],
                    y2: v[1] + z.xy[1],
                    class: 'edge on'
                }))
            }
        for (let board of boards) {
            let [ox, oy] = mini ? [0, 0] : b[board].origin, g = svg('g', {
                transform: 'translate(' + ox + ' ' + oy + ')'
            });
            map.append(g);
            let title = svg('text', {
                x: 10,
                y: -1.2,
                'text-anchor': 'middle',
                class: 'board-title'
            });
            title.textContent = board;
            g.append(title);
            let z = D.glyphs[board],
                sock = all[C.sockets[board]];
            if (z) {
                let [x, y] = sock.xy, r = z.radius;
                g.append(svg('path', {
                    d: `M${x} ${y-r} L${x+r} ${y} L${x} ${y+r} L${x-r} ${y} Z`,
                    class: 'radius'
                }))
            }
            for (let a of b[board].nodes)
                for (let ref of a.orthogonal_neighbors_candidate)
                    if (a.reference_id < ref) {
                        let t = all[ref];
                        g.append(svg('line', {
                            x1: a.xy[0],
                            y1: a.xy[1],
                            x2: t.xy[0],
                            y2: t.xy[1],
                            class: 'edge' + (chosen.has(a.reference_id) && chosen.has(ref) ? ' on' : '')
                        }))
                    }
            for (let a of b[board].nodes) {
                let id = a.reference_id,
                    cl = 'node ' + a.class + (chosen.has(id) ? ' selected' : '') + (fixedNodes().has(id) ? ' fixed' : '');
                let q = svg('g', {
                    transform: 'translate(' + a.xy.join(' ') + ')',
                    class: cl,
                    tabindex: '0',
                    role: 'button',
                    'aria-label': id + ' ' + a.class + (chosen.has(id) ? ' allocated' : ' unallocated')
                });
                let size = a.class === 'legendary' || a.class === 'glyph_socket' ? .39 : a.class === 'rare' ? .34 : .24;
                q.append(a.class === 'gate' ? svg('rect', {
                    x: -size,
                    y: -size,
                    width: 2 * size,
                    height: 2 * size
                }) : svg('circle', {
                    r: size
                }));
                let tt = svg('title');
                tt.textContent = id + ' · ' + a.class + ' · ' + (a.name || a.base.map(v => v.stat).join(', '));
                q.append(tt);
                q.onclick = () => {
                    selectedNode = id;
                    render()
                };
                q.onkeydown = e => {
                    if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        selectedNode = id;
                        render()
                    }
                };
                g.append(q)
            }
        }
        append(info, 'h3', 'Node inspection');
        if (selectedNode && all[selectedNode]) {
            let a = all[selectedNode];
            append(info, 'strong', a.reference_id + ' · ' + a.class);
            append(info, 'p', a.name || '');
            append(info, 'p', 'Captured orientation position ' + a.xy.join(', '));
            for (let z of a.base) append(info, 'div', z.stat + ' ' + z.value + ' ' + z.unit);
            append(info, 'p', chosen.has(selectedNode) ? 'Purchased' : 'Unpurchased');
            let potential = RESULT?.node_preview?.[selectedNode] || [];
            if (potential.length) {
                append(info, 'h3', dirty ? 'Last calculated potential values' : 'Candidate effective values if purchased');
                table(info, ['Contribution', 'Effective', 'Glyph / qualification'], potential.map(z => [human(z.stat), fmt(z.effective) + ' ' + z.unit, z.hold || z.glyph || 'Base value']))
            }
            if (a.requirement) append(info, 'p', a.requirement.attribute + ' threshold candidate');
            for (let z of a.conditional_bonus || []) append(info, 'p', 'Conditional: ' + z.stat + ' ' + z.value + ' ' + z.unit);
            if (fixedNodes().has(selectedNode)) append(info, 'p', 'Attached gate or start; detach/edit topology first.');
            else info.append(btn(chosen.has(selectedNode) ? 'Remove node' : 'Purchase node', () => {
                if (chosen.has(selectedNode)) {
                    D.paragon = D.paragon.filter(x => x !== selectedNode);
                    if (a.class === 'glyph_socket') D.glyphs[a.board] = null
                } else D.paragon.push(selectedNode);
                change()
            }, 'primary'));
            for (let r of RESULT?.contributions.filter(x => x.owner === selectedNode) || []) append(info, 'p', (dirty ? 'Last result: ' : '') + r.stat + ' ' + fmt(r.value) + ' · ' + r.status)
        } else append(info, 'p', 'Select a node.');
        let gp = panel(n, 'Glyph configuration');
        append(gp, 'p', 'The supplied glyphs can be removed, moved or swapped. Enter the displayed glyph level; the engine converts to source index (level minus one). Radius follows provisional source thresholds. Blank level holds unknown dependent values. No duplicate glyphs. Stage a swap before recalculation.');
        for (let [board, z] of Object.entries(D.glyphs).filter(([b]) => D.attachments.order.includes(b))) {
            let d = append(gp, 'div');
            d.className = 'bar';
            append(d, 'strong', board);
            d.append(select([
                ['', 'Empty'], ...Object.keys(C.glyphs).map(k => [k, k])
            ], z?.glyph, v => {
                D.glyphs[board] = v ? {
                    glyph: v,
                    radius: C.glyphs[v].radius,
                    level_index: C.glyphs[v].level_index
                } : null;
                change()
            }));
            if (z) {
                let r = num(z.radius, v => {
                    z.radius = v;
                    z.level_index = null;
                    change()
                }, 1, 5, 1);
                field(d, 'Radius', r);
                let idx = num(z.level_index == null ? null : z.level_index + 1, v => {
                    z.level_index = v == null ? null : v - 1;
                    if (v != null) z.radius = Math.max(...C.global.arGlyphRadiusLevels.map((x, i) => v - 1 >= x ? i + 1 : 0));
                    change()
                }, 1, 101, 1);
                field(d, 'Displayed glyph level', idx);
                let x = RESULT?.glyphs_and_rare_thresholds.find(a => a.board === board);
                if (x) append(d, 'small', (dirty ? 'Last threshold: ' : '') + x.rounded_each + ' / ' + x.required + ' ' + x.attribute)
            }
        }
    }
    const conditionNames = {
        berserking: 'Berserking',
        target_elite: 'Elite target',
        target_vulnerable: 'Vulnerable target',
        channeling: 'Channeling',
        attack_speed_scalar: 'Attack-speed scalar',
        upgrade2: 'WW Upgrade2 (legacy hypothesis)',
        set_active: 'Count-qualified set tier active',
        gate_credit: 'Gate credit model',
        fury_regen_effective: 'Effective in-combat regeneration (Fury/s)',
        offhand_drain: 'Offhand resource drain active',
        crit_probability: 'Critical probability (%)',
        lucky_hit_probability: 'Lucky Hit probability (%)',
        eligible_hits_per_activation: 'Eligible events per scheduled activation',
        wrath_eligible: 'Wrath payout eligible',
        resource_proc_eligible: 'Lucky Hit resource proc eligible'
    };

    function conditions(n) {
        let p = panel(n, 'Arsenal and explicit combat hypotheses');
        append(p, 'p', 'Unknown values deliberately hold their dependents. Source scalar is not card APS or sheet Attack Speed Bonus. These settings do not change your captured character.');
        field(p, 'Whirlwind weapon assignment', select([
            ['', 'Unknown'], ...C.weapons, ['dual', 'Dual wield']
        ], D.class_config.weapon, v => {
            D.class_config.weapon = v || null;
            change()
        }));
        field(p, 'Technique (alternate effects partly held)', select([
            ['', 'Unknown'], ...C.class.expertise.map(x => [x.item, x.item])
        ], D.class_config.technique, v => {
            D.class_config.technique = v || null;
            change()
        }));
        field(p, '2H Mace Expertise rank (captured input)', num(D.class_config.expertise_rank, v => {
            D.class_config.expertise_rank = v;
            change()
        }, 0, 10, 1));
        let grid = append(p, 'div');
        grid.className = 'grid';
        for (let [k, v] of Object.entries(D.conditions)) {
            let element;
            if (['attack_speed_scalar', 'fury_regen_effective', 'crit_probability', 'lucky_hit_probability', 'eligible_hits_per_activation'].includes(k)) element = num(v, x => {
                D.conditions[k] = x;
                change()
            }, 0, 1000);
            else if (k === 'gate_credit') element = select([
                ['', 'Unknown'],
                ['pair', 'One credit per pair'],
                ['endpoint', 'One credit per endpoint']
            ], v, x => {
                D.conditions[k] = x || null;
                change()
            });
            else element = select([
                ['', 'Unknown'],
                ['true', 'On / eligible'],
                ['false', 'Off / ineligible']
            ], v === null ? '' : String(v), x => {
                D.conditions[k] = x === '' ? null : x === 'true';
                change()
            });
            field(grid, conditionNames[k] || k, element)
        }
    }

    function scenarioInputs(n) {
        let p = panel(n, 'Explicit scenario inputs');
        append(p, 'p', 'Values are independent scenario assumptions, not captured-stat residuals. Blank means unknown. These inputs unlock candidate formulas rather than validating mechanics. Keep the same inputs when comparing gear.');
        let group = append(p, 'div');
        group.className = 'grid';
        for (let [k, [lo, hi]] of Object.entries(C.scenario_number_limits)) {
            field(group, ({
                'actual_direct_events_s': 'Explicit direct event rate (/s; not inferred)',
                'actual_dust_events_s': 'Explicit Dust event rate (/s; not inferred)',
                'masterwork_pre_capstone_points': 'Pre-capstone flat affix illustration (points)'
            })[k] || k.replaceAll('_', ' '), num(D.scenario[k], v => {
                D.scenario[k] = v;
                change()
            }, lo, hi, k === 'skill_level' ? 1 : 'any'))
        }
        let q = panel(n, 'Eligibility and conditional branches');
        let grid = append(q, 'div');
        grid.className = 'grid';
        for (let k of C.scenario_boolean_keys) field(grid, ({
            'fixed_glyph_thresholds': 'Assume fixed additional glyph bonus at changed levels (unvalidated)',
            'channeling_offweapon': 'Assume Channeling aspect applies with another assigned weapon'
        })[k] || k.replaceAll('_', ' '), select([
            ['', 'Unknown'],
            ['true', 'On / included'],
            ['false', 'Off / excluded']
        ], D.scenario[k] === null ? '' : String(D.scenario[k]), v => {
            D.scenario[k] = v === '' ? null : v === 'true';
            change()
        }));
        field(q, 'Dual-wield direct payload model', select([
            ['', 'Unknown — hold actual assignment'],
            ['alternating', 'Equal alternating card turns (hypothesis)']
        ], D.scenario.dual_event_model, v => {
            D.scenario.dual_event_model = v || null;
            change()
        }));
        field(q, 'Ramaladni drain denominator hypothesis', select([
            ['', 'Unknown'],
            ['current', 'Current Fury'],
            ['maximum', 'Explicit maximum Fury'],
            ['explicit', 'Explicit denominator']
        ], D.scenario.ramaladni_drain_basis, v => {
            D.scenario.ramaladni_drain_basis = v || null;
            change()
        }));
        field(q, 'Whirlwind source payload family hypothesis', select([
            ['', 'Unknown'],
            ['payload0', 'Payload 0'],
            ['payload5', 'Payload 5']
        ], D.scenario.payload_branch, v => {
            D.scenario.payload_branch = v || null;
            change()
        }));
        append(q, 'p', 'Frozen resistance calibration is measurement-assisted; selected damage stack is a theoretical comparison only. No actual hit rate is inferred from source cadence.');
    }

    render()
    return result => {
        RESULT = result;
        render()
    }
}
