"""Generate build-only overlays for the pinned mock apps. Run in the demo directory."""
import re
from pathlib import Path


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected one match for {old!r}. Check upstream revision.')
    return text.replace(old, new)


def layout():
    source = Path('claw3d/src/app/layout.tsx').read_text()
    weights = {'bebas-neue': [400], 'ibm-plex-sans': [400, 500, 600, 700],
               'ibm-plex-mono': [400, 500, 600]}
    fonts = ''.join(f'import "@fontsource/{family}/latin-{weight}.css";\n'
                    for family, sizes in weights.items() for weight in sizes)
    text = (source[:source.index('import { Bebas')] + 'import Script from "next/script";\n'
            + fonts + source[source.index('import "./globals'):source.index('const display')]
            + source[source.index('export default'):])
    text = replace_once(text, 'className={`${display.variable} ${sans.variable} ${mono.variable} antialiased`}',
                        """className="antialiased" style={{"--font-display":"'Bebas Neue',sans-serif","--font-mono":"'IBM Plex Mono',monospace","--font-sans":"'IBM Plex Sans',sans-serif"} as React.CSSProperties}""")
    text = replace_once(text, '</body>', '<Script src="/demo-switch.js" strategy="afterInteractive" /></body>')
    return replace_once(text, 'title: "Claw3D"', 'title: "Claw3D · 离线演示"')


def main():
    overlays = {'layout.tsx': layout()}
    for path in ('features/retro-office/RetroOffice3D.tsx',
                 'features/agents/components/AgentAvatarPreview3D.tsx'):
        file = Path('claw3d/src', path)
        overlays[file.name] = replace_once(file.read_text(), 'Environment preset="city"',
                                           'Environment files="/city.hdr"')
    font = Path('claw3d/node_modules/troika-three-text/dist/troika-three-text.esm.js')
    overlays[font.name] = replace_once(font.read_text(), 'defaultFontURL: null,',
                                       "defaultFontURL: '/demo.ttf',")
    # The disconnected Main placeholder should not suppress agents.list on connect.
    screen = Path('claw3d/src/features/office/screens/OfficeScreen.tsx')
    overlays[screen.name], count = re.subn(
        r'(hydrateAgents\(\[createDemoMainAgentSeed\(\)\], MAIN_AGENT_ID\);\s*)setAgentsLoaded\(true\);',
        r'\1setAgentsLoaded(false);', screen.read_text())
    if count != 2:
        raise ValueError('Unexpected demo roster initialization')
    office = Path('office/dist/index.html')
    html = office.read_text()
    if '/demo-switch.js' not in html:
        html = replace_once(html, '</body>', '<script src="/demo-switch.js" defer></script></body>')
        html = replace_once(html, '<title>OpenClaw Office</title>', '<title>OpenClaw Office · 离线演示</title>')
        office.write_text(html)
    for name, text in overlays.items():
        Path(name).write_text(text)


if __name__ == '__main__':
    main()
