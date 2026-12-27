import base64

THEMES = {
    "Chess.com": ("#EBECD0", "#739552", "#F5F682"),
    "Классика": ("#F0D9B5", "#B58863", "#CDD26A"),
    "Океан": ("#DEE3E6", "#7898AF", "#7BB7D6"),
    "Графит": ("#444852", "#2C2F36", "#5FAF82"),
}
THEME_NAMES = list(THEMES.keys())

_SVG_CACHE = {}

def get_piece_svg_b64(symbol):
    if symbol in _SVG_CACHE:
        return _SVG_CACHE[symbol]

    is_w = symbol.isupper()
    p = symbol.lower()

    fill = "#FCFBF8" if is_w else "#2E2C2A"
    stroke = "#2A2826" if is_w else "#161514"
    detail = "#3C3A37" if is_w else "#DCDAD7"

    base_svg = f'''
    <ellipse cx="50" cy="86" rx="32" ry="6" fill="rgba(0,0,0,0.22)"/>
    <polygon points="18,86 82,86 76,76 24,76" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
    <rect x="23" y="70" width="54" height="7" rx="3.5" fill="{fill}" stroke="{stroke}" stroke-width="3"/>
    '''

    body = ""
    if p == 'p':
        body = f'''
        <path d="M 28,70 Q 38,54 41,38 L 59,38 Q 62,54 72,70 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <rect x="34" y="33" width="32" height="6" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="3"/>
        <circle cx="50" cy="21" r="14" fill="{fill}" stroke="{stroke}" stroke-width="3"/>
        '''
    elif p == 'r':
        body = f'''
        <path d="M 28,70 Q 33,50 35,32 L 65,32 Q 67,50 72,70 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <rect x="30" y="27" width="40" height="6" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="3"/>
        <polygon points="27,27 73,27 73,11 63,11 63,19 55,19 55,11 45,11 45,19 37,19 37,11 27,11" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        '''
    elif p == 'n':
        body = f'''
        <path d="M 28,70 L 72,70 Q 77,38 62,14 L 54,6 L 51,14 L 42,14 Q 20,25 25,38 Q 38,34 44,36 Q 34,52 28,70 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <path d="M 61,22 Q 68,40 64,60" fill="none" stroke="{detail}" stroke-width="2.5" stroke-linecap="round"/>
        <circle cx="38" cy="25" r="2.5" fill="{detail}"/>
        '''
    elif p == 'b':
        body = f'''
        <path d="M 28,70 Q 37,54 39,40 L 61,40 Q 63,54 72,70 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <rect x="33" y="35" width="34" height="6" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="3"/>
        <path d="M 39,35 Q 29,20 50,8 Q 71,20 61,35 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <line x1="46" y1="21" x2="55" y2="30" stroke="{detail}" stroke-width="2.5" stroke-linecap="round"/>
        <circle cx="50" cy="5" r="4.5" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>
        '''
    elif p == 'q':
        body = f'''
        <path d="M 27,70 Q 36,52 36,40 L 64,40 Q 64,52 73,70 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <rect x="32" y="35" width="36" height="6" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="3"/>
        <polygon points="35,35 65,35 77,14 62,27 57,9 50,26 43,9 38,27 23,14" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <circle cx="23" cy="12" r="3.5" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>
        <circle cx="43" cy="7" r="3.5" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>
        <circle cx="57" cy="7" r="3.5" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>
        <circle cx="77" cy="12" r="3.5" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>
        '''
    elif p == 'k':
        body = f'''
        <path d="M 26,70 Q 35,52 35,40 L 65,40 Q 65,52 74,70 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <rect x="31" y="35" width="38" height="6" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="3"/>
        <path d="M 34,35 Q 24,18 50,14 Q 76,18 66,35 Z" fill="{fill}" stroke="{stroke}" stroke-width="3" stroke-linejoin="round"/>
        <line x1="50" y1="14" x2="50" y2="2" stroke="{detail}" stroke-width="3.5" stroke-linecap="round"/>
        <line x1="42" y1="7" x2="58" y2="7" stroke="{detail}" stroke-width="3.5" stroke-linecap="round"/>
        '''

    ns = "http://" + "www.w3.org/2000/svg"
    svg = f'<svg xmlns="{ns}" viewBox="0 0 100 100">{base_svg}{body}</svg>'

    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    _SVG_CACHE[symbol] = b64
    return b64
