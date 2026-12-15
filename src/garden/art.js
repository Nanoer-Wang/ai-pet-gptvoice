const icons = {
  heart:'<path fill="#fc8387" stroke="#db6269" d="M12 21C9 19 2 14 2 8A5.5 5.5 0 0 1 12 5A5.5 5.5 0 0 1 22 8Q22 14 12 21Z"/>',
  spark:'<path fill="#ffcc62" stroke="#c58729" d="M13 2L4 14H11L10 22L20 9H13Z"/>',
  bowl:'<path fill="#ffc98c" stroke="#a5643c" d="M3 11Q3 6 8 7Q11 0 15 6Q21 5 21 11Z"/><path d="M2 11H22Q20 21 12 21T2 11Z" fill="#ff9d61" stroke="#b25a35"/>',
  smile:'<circle cx="12" cy="12" r="10" fill="#ffda65" stroke="#d79c33"/><path d="M8 9v1M16 9v1M8 14Q12 20 16 14"/>',
  quiet:'<path d="M11 4L5 9H2V15H5L11 20ZM16 9L22 15M16 15L22 9"/>',
  loud:'<path d="M11 4L5 9H2V15H5L11 20ZM15 8Q19 12 15 16M18 5Q25 12 18 19"/>',
  gear:'<path d="M9 4L10 2H14L15 4L17 5L20 5L22 9L20 11V13L22 15L20 19L17 19L15 20L14 22H10L9 20L7 19L4 19L2 15L4 13V11L2 9L4 5L7 5Z"/><circle cx="12" cy="12" r="3.3"/>',
  chatIcon:'<path d="M21 11Q21 3 12 3Q2 3 2 11Q2 16 6 18L5 22L11 19Q21 19 21 11Z"/><path d="M8 11h.1M12 11h.1M16 11h.1" stroke-width="2.6"/>',
  micro:'<rect x="8.5" y="2" width="7" height="13" rx="3.5"/><path d="M5 11Q5 19 12 19Q19 19 19 11M12 19V22"/>',
  arrow:'<path d="M12 20V4M5 11L12 4L19 11" stroke-width="2.6"/>',
  down:'<path d="M5 9L12 16L19 9"/>'
}
const drawings = {
  fish:'<g transform="rotate(-16 32 32)"><path d="M18 32Q37 10 53 27L60 32Q45 55 18 35L6 44L8 32L5 21Z" fill="#79cce0"/><path d="M40 21Q32 32 40 44Q55 42 60 32Q51 20 40 21Z" fill="#fff0c6"/><path d="M23 29L29 33L22 36M48 29h1" stroke-width="4"/><path d="M29 22L32 15L41 20" fill="#67c1de"/></g>',
  dinner:'<path d="M9 38Q5 22 16 24Q18 15 26 20Q30 5 40 16Q51 13 51 26Q59 27 54 36" fill="#efae63"/><path d="M17 23L21 26M34 20L32 23M43 26H46"/><path d="M6 34H58L52 53Q31 59 12 53Z" fill="#ff976b"/><rect x="4" y="30" width="56" height="9" rx="4" fill="#fff3d1"/><path d="M27 49Q32 39 37 49Z" fill="#fff3d1" stroke="#fff3d1"/>',
  yarn:'<path d="M37 51Q44 42 50 51T61 47"/><circle cx="29" cy="31" r="23" fill="#ff999d"/><path d="M11 18Q42 20 49 43M19 11Q45 16 52 35M30 25Q14 40 22 52M40 32Q27 40 31 54M23 22Q9 32 12 43M45 37L36 52" fill="none" stroke="#b95c65"/><path d="M17 16l5 -2" stroke="#fff5dc"/>',
  moon:'<path d="M32 8Q11 38 55 41A25 25 0 1 1 32 8Z" fill="#ffcf61"/><path d="M46 9L49 17L57 20L49 23L46 31L43 23L35 20L43 17Z" fill="#fff4b3"/><path d="M13 36q4 5 8 0M27 44l3 -1"/>',
  pat:'<g transform="rotate(12 32 32)" fill="#fff8ed"><path d="M17 55Q4 50 8 37Q0 26 10 22Q12 8 24 12Q30 0 39 11Q54 7 54 22Q66 26 54 41Q52 57 35 55Z"/><g fill="#ffa19c" stroke="none"><ellipse cx="18" cy="26" rx="5" ry="6"/><ellipse cx="31" cy="19" rx="5" ry="6"/><ellipse cx="44" cy="24" rx="5" ry="6"/><path d="M18 42Q30 19 44 39Q49 51 32 46Q15 52 18 42Z"/></g></g>'
}
document.body.insertAdjacentHTML('afterbegin','<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>'+
  Object.entries({...icons,...drawings}).map(([id,art])=>'<symbol id="'+id+'" viewBox="0 0 '+(drawings[id]?'64 64':'24 24')+'"><g fill="none" stroke="'+(drawings[id]?'#734535':'currentColor')+'" stroke-width="'+(drawings[id]?3:2)+'" stroke-linecap="round" stroke-linejoin="round">'+art+'</g></symbol>').join('')+'</defs></svg>')
function icon(id){return '<svg class="ico" aria-hidden="true"><use href="#'+id+'"/></svg>'}
for(const [key,label,art] of [['hunger','饱食','bowl'],['energy','精力','spark'],['happiness','快乐','smile']]){
 document.querySelector('.stats').insertAdjacentHTML('beforeend','<div id="'+key+'"><div>'+icon(art)+label+'<b></b></div><i></i></div>')
}
for(const [key,label,art] of [['feed','喂食','dinner'],['play','玩耍','yarn'],['pat','摸摸','pat'],['sleep','休息','moon']]){
 document.querySelector('nav').insertAdjacentHTML('beforeend','<button data-act="'+key+'">'+icon(art)+label+'</button>')
}
