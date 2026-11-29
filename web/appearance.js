// Restore appearance before the first page paint, without waiting for account data.
const sundayThemeKey='sunday-theme';
function setSundayTheme(theme,persist=true){
 const chosen=theme==='evil-winter'?'evil-winter':'sunday';
 document.documentElement.dataset.theme=chosen;
 if(persist)try{localStorage.setItem(sundayThemeKey,chosen)}catch{}
 const meta=document.querySelector('meta[name="theme-color"]');
 if(meta)meta.content=chosen==='evil-winter'?'#080e14':'#ffffff';
}
try{setSundayTheme(localStorage.getItem(sundayThemeKey),false)}catch{setSundayTheme('sunday',false)}

function sunnyAvatar(state='still'){if(document.documentElement.dataset.theme==='evil-winter')return moonAvatar(state);return `<svg class="sunny" data-state="${state}" viewBox="0 0 48 48" aria-hidden="true"><g class="sunny-motion"><g class="sunny-body"><g class="sunny-arm" stroke="var(--sun)" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" fill="none"><path d="M35 29q7 0 7-8m0 0-3-2m3 2 1-4m-1 4 3-2"/></g><g class="sunny-rays" stroke="var(--sun)" stroke-linecap="round" fill="none"><path stroke-width="3" d="M24 3v4m0 34v4M3 24h4m34 0h4"/><path stroke-width="2.5" d="m9 9 3 3m24 24 3 3M9 39l3-3m24-24 3-3"/></g><circle cx="24" cy="24" r="13.5" fill="var(--sun)"/><g class="sunny-face"><g class="sunny-cheeks" fill="var(--sunny-cheek)"><ellipse cx="16" cy="27" rx="2.6" ry="1.5"/><ellipse cx="32" cy="27" rx="2.6" ry="1.5"/></g><g class="sunny-expression-eyes" fill="var(--sunday-face)"><g class="sunny-open-eyes"><ellipse cx="19.5" cy="23.5" rx="1.5" ry="2"/><ellipse class="sunny-right-eye" cx="28.5" cy="23.5" rx="1.5" ry="2"/></g><path class="sunny-wink-eye" d="m26.5 23 3.5 1-3.5 1" fill="none" stroke="var(--sunday-face)" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/><path class="sunny-happy-eyes" d="M17.5 24q2-3 4 0m5 0q2-3 4 0" fill="none" stroke="var(--sunday-face)" stroke-width="1.5" stroke-linecap="round"/></g><g class="sunny-shades"><path d="M13 19.5h22m-12 2h2" fill="none" stroke="#15202b" stroke-width="1.8" stroke-linecap="round"/><path d="M14 19.5h9l-.8 4.2q-.4 2-3.6 2t-3.8-2ZM25 19.5h9l-.8 4.2q-.4 2-3.6 2t-3.8-2Z" fill="#15202b"/></g><g class="sunny-mouth" stroke="var(--sunday-face)" stroke-width="1.8" stroke-linecap="round" fill="none"><path class="sunny-smile" d="M20.5 29q4 3.5 7.5-1"/><path class="sunny-thinking-mouth" d="M23 30q2-1 4-.5"/><path class="sunny-happy-mouth" d="M20 28.5q4 7 8 0Z" fill="var(--sunday-face)"/></g></g></g></g></svg>`}
function moonAvatar(state='still'){state=['still','idle','thinking'].includes(state)?state:'still';return `<svg class="sunny sunny-moon" data-state="${state}" viewBox="0 0 48 48" aria-hidden="true"><g class="sunny-motion"><g class="moon-companion-placement" transform="translate(17 -1.2) scale(.6)" opacity=".82"><g class="moon-star"><path d="m35 14.5 2.2 4.7 5.2.7-3.8 3.7.9 5.2-4.5-2.5-4.5 2.5.9-5.2-3.8-3.7 5.2-.7Z" fill="var(--winter-ice)" stroke="var(--winter-ice)" stroke-width=".8" stroke-linejoin="round"/><g class="moon-star-eyes" fill="#132331"><ellipse cx="33" cy="21.5" rx=".7" ry=".9"/><ellipse cx="37" cy="21.5" rx=".7" ry=".9"/></g><path d="M33.7 24q1.3 1.3 2.6 0" fill="none" stroke="#132331" stroke-width=".8" stroke-linecap="round"/></g></g><g class="sunny-body"><g class="moon-pose" transform="rotate(-12 24 24)"><path class="moon-silhouette" d="M31 2C15-2 1 10 2.5 26C4 43 21 51 36 44C24 44 16 35 17 23C17.8 12 22 3 31 2Z" fill="#d3e3ee"/><path d="M16 7C7 12 4 23 7 31" fill="none" stroke="#a6c5d9" stroke-width="1" stroke-linecap="round" opacity=".4"/><g class="moon-face" transform="translate(-2 -9.6) rotate(-5 15 34)" stroke="#132331" stroke-linecap="round" stroke-linejoin="round" fill="none">
<g class="moon-eyes">
<path class="moon-pupil" d="M10.5 31.4 12.7 32Q12.6 33.2 11.5 33.1Q10.5 32.9 10.5 31.4Z" fill="#132331" stroke="none"/>

<g class="moon-right-eye"><path class="moon-pupil" d="M15.9 32 18.1 31.3Q18 32.9 17 33Q16 33 15.9 32Z" fill="#132331" stroke="none"/></g>
<path class="moon-wink" d="M15.9 32q1.1-.9 2.2-.2" stroke-width="1.1"/>
</g>
<path class="moon-brow" d="m10.1 28.9 2.8 1.1m2.7-.1 2.9-1.3" stroke-width=".9"/>
<path class="moon-smirk" d="M12.6 36.6q2.5 1.4 4.6-1.1m-.3-.5.4 1" stroke-width="1.1"/>
<path class="moon-pleased-mouth" d="M12.6 36.2q2.7 2 4.8-1" stroke-width="1.1"/>
<path class="moon-thinking-mouth" d="m13.6 36.8 2.6-.4" stroke-width="1"/>
</g></g></g></g></svg>`}

// Use exactly the same character artwork on launch and in the conversation.
customElements.define('sunday-opening-character',class extends HTMLElement{
 connectedCallback(){this.innerHTML=sunnyAvatar('idle')}
});
