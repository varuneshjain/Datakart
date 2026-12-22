// Simple clothing drawings for the home page.

export function Jacket() {
  return (
    <svg viewBox="0 0 300 340" className="size-full" role="img" aria-label="Puffer jacket">
      <path d="M95 40 Q150 70 205 40 L265 80 L292 230 L250 240 L235 150 L235 320 L65 320 L65 150 L50 240 L8 230 L35 80 Z" fill="#F08A4B" />
      <path d="M65 110 H235 M65 160 H235 M65 210 H235 M65 260 H235" stroke="#C9612A" strokeWidth="6" fill="none" />
      <path d="M150 66 V320" stroke="#7A3514" strokeWidth="5" />
      <path d="M95 40 Q150 92 205 40 Q150 58 95 40 Z" fill="#C9612A" />
    </svg>
  );
}

export function Kurta() {
  return (
    <svg viewBox="0 0 300 340" className="size-full" role="img" aria-label="Kurta">
      <path d="M110 30 Q150 50 190 30 L245 60 L275 180 L240 188 L222 110 L232 330 L68 330 L78 110 L60 188 L25 180 L55 60 Z" fill="#46C2B8" />
      <path d="M150 42 V140" stroke="#0E6464" strokeWidth="5" />
      <path d="M110 30 Q150 72 190 30" stroke="#0E6464" strokeWidth="5" fill="none" />
      <path d="M75 300 H225" stroke="#F2C14E" strokeWidth="8" />
      <circle cx="150" cy="70" r="4" fill="#0E6464" />
      <circle cx="150" cy="95" r="4" fill="#0E6464" />
      <circle cx="150" cy="120" r="4" fill="#0E6464" />
    </svg>
  );
}

export function Hoodie() {
  return (
    <svg viewBox="0 0 300 340" className="size-full" role="img" aria-label="Hoodie">
      <path d="M100 60 Q150 0 200 60 L262 92 L292 250 L252 258 L235 160 L235 318 L65 318 L65 160 L48 258 L8 250 L38 92 Z" fill="#7C9BE0" />
      <path d="M105 62 Q150 20 195 62 Q150 110 105 62 Z" fill="#3E5FA8" />
      <path d="M100 230 H200 L188 290 H112 Z" fill="#5E7FCC" />
      <path d="M138 98 V150 M162 98 V150" stroke="#FFFFFF" strokeWidth="4" strokeLinecap="round" />
    </svg>
  );
}

export function TShirt() {
  return (
    <svg viewBox="0 0 300 340" className="size-full" role="img" aria-label="T-shirt">
      <path d="M105 50 Q150 80 195 50 L275 92 L252 160 L222 146 L222 310 L78 310 L78 146 L48 160 L25 92 Z" fill="#F4C653" />
      <path d="M105 50 Q150 96 195 50" stroke="#B8860B" strokeWidth="6" fill="none" />
      <rect x="118" y="170" width="64" height="40" rx="8" fill="#B8860B" opacity=".35" />
    </svg>
  );
}
