import type { SVGProps } from "react";

const base = { width: 20, height: 20, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true } as const; // prettier-ignore
type P = SVGProps<SVGSVGElement>;
export const BellIcon = (p: P) => (<svg {...base} {...p}><path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>); // prettier-ignore
export const MenuIcon = (p: P) => (<svg {...base} {...p}><path d="M4 6h16M4 12h16M4 18h16" /></svg>); // prettier-ignore
export const CloseIcon = (p: P) => (<svg {...base} {...p}><path d="M6 6l12 12M18 6L6 18" /></svg>); // prettier-ignore
export const CheckIcon = (p: P) => (<svg {...base} {...p}><path d="M20 6 9 17l-5-5" /></svg>); // prettier-ignore
export const PinIcon = (p: P) => (<svg {...base} {...p}><path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0" /><circle cx="12" cy="10" r="3" /></svg>); // prettier-ignore
export const SearchIcon = (p: P) => (<svg {...base} {...p}><circle cx="11" cy="11" r="8" /><path d="m21 21-4.3-4.3" /></svg>); // prettier-ignore
export const ImageIcon = (p: P) => (<svg {...base} {...p}><rect x="3" y="3" width="18" height="18" rx="2" /><circle cx="9" cy="9" r="2" /><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21" /></svg>); // prettier-ignore
export const CameraIcon = (p: P) => (<svg {...base} {...p}><path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z" /><circle cx="12" cy="13" r="3" /></svg>); // prettier-ignore
export const RecycleIcon = (p: P) => (<svg {...base} {...p}><path d="M9 17a7 7 0 0 1 12-5l2-2v6h-6l2-2a4 4 0 0 0-7 3zM15 7a7 7 0 0 1-12 5l-2 2V8h6L5 10a4 4 0 0 0 7-3z" transform="translate(0 0) scale(.9) translate(1.3 1.3)" /></svg>); // prettier-ignore
