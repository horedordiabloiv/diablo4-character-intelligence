"""Synthetic subset of the builder's purchased + granted rank and card paths."""
from decimal import Decimal


class Barbarian:
    key = 'Barbarian'

    def compile(self, g, c, rules, items):
        warnings = ['Technique effects, Expertise, resource and combat predictions unavailable in demo']
        for name in c['skills'].keys() - rules['skills'].keys():
            warnings.append('Unsupported skill ' + name)
        for name, spec in rules['skills'].items():
            rank = c['skills'].get(name)
            if rank is not None and (type(rank) is not int or not 0 <= rank <= spec['max']):
                raise ValueError('Invalid purchased rank')
            links = [g.source('purchased/'+name, 'ranks', rank, 'manual purchase')]
            for key, item in items.items():
                if name in item['grants']:
                    value = item['grants'][name]
                    if type(value) is not int or value < 0:
                        raise ValueError('Invalid grant')
                    links.append(g.source('grant/'+key+'/'+name, 'ranks', value,
                                          item['slot'], item.get('when')))
            label = name+' rank'
            g.rule(label, 'ranks', links, places=0)
            total = g.run()['results'][label]['value']
            ratio = spec.get('table', {}).get(total)
            if ratio is None:
                warnings.append('Missing synthetic table entry for '+label)
            g.rule(name+' coefficient', '1', [
                g.source('table/'+name, '1', ratio, {'depends_on':label,'index':total})])
        slot = c['class_config'].get('weapon')
        weapon = items.get(c['assignments'].get(slot)) if slot in rules['weapon_slots'] else None
        bounds = weapon.get('range') if weapon else None
        if bounds and (len(bounds)!=2 or not 0 <= bounds[0] <= bounds[1]):
            raise ValueError('Invalid card range')
        g.rule('Card midpoint', 'damage', [
            g.source('weapon/'+side, 'damage', bounds[i] if bounds else None,
                     {'slot':slot,'item':c['assignments'].get(slot)})
            for i,side in enumerate(('minimum','maximum'))])
        g.rules['Card midpoint']['operation'] = 'mean'
        g.rules['Card midpoint']['bucket'] = 'descriptive'
        return warnings
