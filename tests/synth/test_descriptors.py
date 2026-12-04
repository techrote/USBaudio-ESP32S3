#!/usr/bin/env python3
"""Negative qualification of actual compiled UAC/MIDI descriptor inputs.

Pass either or both profile ELFs/objects. Mutations target binding, entity/format
interpretation, endpoint admission and MIDI routing. They do not claim exhaustive
USB compliance or physical admission. Original descriptor bytes must first pass.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('descriptor_check', ROOT/'tools/synth/descriptor_check.py')
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)


def blocks(config):
    position, interface, result = 0, None, []
    while position < len(config):
        descriptor = config[position:position+config[position]]
        if descriptor[1] == 4:
            interface = tuple(descriptor[2:4])
        result.append((position, interface, descriptor))
        position += len(descriptor)
    return result


def mutation_cases(device, config, midi):
    cases = []
    parsed = blocks(config)

    def device_byte(name, offset, value):
        changed = bytearray(device); changed[offset] = value
        cases.append((name, bytes(changed), config))

    def config_byte(name, offset, value):
        changed = bytearray(config); changed[offset] = value
        cases.append((name, device, bytes(changed)))

    def locate(interface, dtype, subtype=None):
        return next(offset for offset, parent, b in parsed
                    if parent == interface and b[1] == dtype and (subtype is None or b[2] == subtype))

    device_byte('device length wrong', 0, 17)
    device_byte('device type wrong', 1, 2)
    device_byte('USB version inconsistent with known profile', 3, 1)
    device_byte('device composite class wrong', 4, 0xff)
    device_byte('EP0 size wrong', 7, 32)
    device_byte('wrong profile PID', 10, 0xa1 if midi else 0xb1)
    device_byte('zero device configurations', 17, 0)
    config_byte('configuration total length wrong', 2, config[2]-1)
    config_byte('interface count wrong', 4, config[4]+1)
    config_byte('configuration mandatory bit7 clear', 7, 0)
    config_byte('zero descriptor length', 9, 0)
    config_byte('unknown descriptor type', 10, 0x99)

    ac = locate((0, 0), 4)
    alternate_zero = locate((1, 0), 4)
    alternate_stream = locate((1, 1), 4)
    config_byte('UAC AC vendor class instead of audio', ac+5, 0xff)
    config_byte('UAC AC subclass wrong', ac+6, 2)
    config_byte('UAC AC protocol downgraded', ac+7, 0)
    config_byte('zero-bandwidth alternate declares endpoint', alternate_zero+4, 1)
    config_byte('duplicate interface alternate', alternate_zero+2, 0)
    config_byte('capture alternate number wrong', alternate_stream+3, 2)
    config_byte('capture interface class wrong', alternate_stream+5, 0xff)
    header = locate((0, 0), 0x24, 1)
    clock = locate((0, 0), 0x24, 10)
    terminal = locate((0, 0), 0x24, 2)
    feature = locate((0, 0), 0x24, 6)
    output = locate((0, 0), 0x24, 3)
    config_byte('AC class total length wrong', header+6, 0)
    config_byte('clock entity ID breaks references', clock+3, 5)
    config_byte('clock frequency control writable', clock+5, 7)
    config_byte('input terminal clock reference wrong', terminal+7, 3)
    config_byte('input channel count inconsistent', terminal+8, 1)
    config_byte('feature unit source wrong', feature+4, 4)
    config_byte('unsupported per-channel feature controls', feature+9, 15)
    config_byte('output is no longer USB streaming terminal', output+4, 0)
    config_byte('output source graph wrong', output+7, 4)

    general = locate((1, 1), 0x24, 1)
    format_type = locate((1, 1), 0x24, 2)
    endpoint = locate((1, 1), 5)
    cs_endpoint = locate((1, 1), 0x25, 1)
    config_byte('AS bFormatType disagrees with Type-I', general+5, 3)
    config_byte('AS bmFormats advertises no PCM', general+6, 0)
    config_byte('AS channel map inconsistent', general+11, 1)
    config_byte('AS subslot inconsistent with PCM16', format_type+4, 4)
    config_byte('AS bit depth inconsistent with PCM16', format_type+5, 24)
    config_byte('capture endpoint direction reversed', endpoint+2, 1)
    config_byte('capture endpoint transfer type bulk', endpoint+3, 2)
    config_byte('capture packet not frame aligned', endpoint+4, 193)
    config_byte('capture cadence wrong', endpoint+6, 2)
    config_byte('UAC CS endpoint subtype wrong', cs_endpoint+2, 2)
    reordered = (config[:endpoint] + config[cs_endpoint:cs_endpoint+config[cs_endpoint]] +
                 config[endpoint:cs_endpoint] + config[cs_endpoint+config[cs_endpoint]:])
    cases.append(('UAC CS descriptor precedes its standard endpoint', device, reordered))
    removed = bytearray(config[:cs_endpoint] + config[cs_endpoint+config[cs_endpoint]:])
    removed[2:4] = len(removed).to_bytes(2, 'little')
    cases.append(('required UAC CS isoch endpoint removed with repaired total', device, bytes(removed)))
    cases.append(('configuration truncated within final descriptor', device, config[:-1]))

    if midi:
        midi_ac = locate((2, 0), 4)
        midi_ac_header = locate((2, 0), 0x24, 1)
        midi_stream = locate((3, 0), 4)
        midi_header = locate((3, 0), 0x24, 1)
        in_jacks = [o for o, parent, b in parsed if parent == (3, 0) and b[1:3] == bytes([0x24, 2])]
        out_jacks = [o for o, parent, b in parsed if parent == (3, 0) and b[1:3] == bytes([0x24, 3])]
        midi_eps = [o for o, parent, b in parsed if parent == (3, 0) and b[1] == 5]
        midi_cs_eps = [o for o, parent, b in parsed if parent == (3, 0) and b[1] == 0x25]
        config_byte('MIDI AC class wrong', midi_ac+5, 0xff)
        config_byte('MIDI AC streaming interface collection wrong', midi_ac_header+8, 1)
        config_byte('MIDI stream class wrong', midi_stream+5, 0xff)
        config_byte('MIDI streaming bcdMSC invalid', midi_header+3, 0xff)
        config_byte('MIDI streaming total length wrong', midi_header+5, 0)
        config_byte('MIDI reserved IN jack type zero', in_jacks[0]+3, 0)
        config_byte('MIDI duplicate jack ID', in_jacks[1]+4, 1)
        config_byte('MIDI OUT jack source missing', out_jacks[0]+6, 99)
        config_byte('MIDI OUT jack declares two pins', out_jacks[0]+5, 2)
        config_byte('MIDI OUT endpoint direction wrong', midi_eps[0]+2, 0x82)
        config_byte('MIDI IN endpoint packet size wrong', midi_eps[1]+4, 32)
        config_byte('MIDI endpoint associates wrong jack', midi_cs_eps[0]+4, 4)
        config_byte('MIDI endpoint embedded jack count wrong', midi_cs_eps[1]+3, 2)
        start, middle = midi_eps[0], midi_cs_eps[0]
        end = middle + config[middle]
        reordered = config[:start]+config[middle:end]+config[start:middle]+config[end:]
        cases.append(('MIDI CS descriptor precedes its standard endpoint', device, reordered))
    return cases


def qualify(path, profile):
    source = CHECKER.symbols(path, ['desc_device', 'desc_configuration'])
    device, config = source['desc_device'], source['desc_configuration']
    positive = CHECKER.validate(device, config, profile == 'midi')
    negative = []
    for name, mutated_device, mutated_config in mutation_cases(device, config, profile == 'midi'):
        try:
            CHECKER.validate(mutated_device, mutated_config, profile == 'midi')
        except ValueError as error:
            negative.append({'case': name, 'status': 'REJECTED', 'reason': str(error)})
        else:
            raise RuntimeError(f'{profile}: invalid/profile-inconsistent mutation accepted: {name}')
    # Bad ELF lengths must fail cleanly, not accidentally slice an object or pass.
    elf_negative = []
    with tempfile.TemporaryDirectory(prefix='synth-descriptor-negative-') as temp:
        bad = Path(temp)/'bad.elf'
        for name, content in [('empty ELF', b''), ('magic-only ELF', b'\x7fELF'),
                              ('truncated ELF header', path.read_bytes()[:24])]:
            bad.write_bytes(content)
            try:
                CHECKER.symbols(bad, ['desc_device', 'desc_configuration'])
            except ValueError as error:
                elf_negative.append({'case': name, 'status': 'REJECTED', 'reason': str(error)})
            else:
                raise RuntimeError(f'{name} unexpectedly accepted')
        if CHECKER.elf_machine(path) != 94:
            try:
                CHECKER.require_target_elf(path)
            except ValueError as error:
                elf_negative.append({'case': 'host object cannot claim target build', 'status': 'REJECTED', 'reason': str(error)})
            else:
                raise RuntimeError('host object mislabeled as target ELF')
        else:
            CHECKER.require_target_elf(path)
    return {'profile': profile, 'status': 'PASS', 'input': str(path),
            'input_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'elf_machine': CHECKER.elf_machine(path),
            'positive_check_count': positive['check_count'],
            'descriptor_negative_count': len(negative), 'elf_negative_count': len(elf_negative),
            'mutations': negative, 'elf_mutations': elf_negative,
            'physical_admission': 'NOT-RUN'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--uac-elf', type=Path)
    parser.add_argument('--midi-elf', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if not args.uac_elf and not args.midi_elf:
        parser.error('pass --uac-elf and/or --midi-elf (compiled objects are also accepted)')
    results = []
    for profile in ('uac', 'midi'):
        path = getattr(args, profile+'_elf')
        if path:
            results.append(qualify(path, profile))
    receipt = {'schema': 'synth-descriptor-negative-v1', 'status': 'PASS',
               'evidence_class': 'HOST-REPRODUCED-VALIDATOR-NEGATIVES',
               'checker_sha256': hashlib.sha256((ROOT/'tools/synth/descriptor_check.py').read_bytes()).hexdigest(),
               'profiles': results, 'descriptor_negative_count': sum(r['descriptor_negative_count'] for r in results),
               'elf_negative_count': sum(r['elf_negative_count'] for r in results)}
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2)+'\n')
    print(json.dumps({k: receipt[k] for k in ('status', 'descriptor_negative_count', 'elf_negative_count')}))


if __name__ == '__main__':
    main()
