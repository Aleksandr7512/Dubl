﻿(function(){
  function cl(t){
    if(!t||t.indexOf("нажмите")<0)return t;
    var a=t.split(";"),r=[];
    for(var k=0;k<a.length;k++){
      var x=a[k],d=x.indexOf(":\\");
      if(d<1)continue;
      x=x.substring(d-1).trim();
      var m=x.indexOf(" — ");
      if(m>2)x=x.substring(0,m);
      r.push(x.trim());
    }
    return r.length?r.join("\n"):t;
  }
  var c=null,s=null;
  var o=setStatus;
  setStatus=function(t){
    var u=cl(t||"");
    o(u);
    if(!u.trim())return;
    var es=document.querySelectorAll("div,span,p");
    for(var i=0;i<es.length;i++){
      var e=es[i];
      if((e.textContent||"").trim()!==u.trim())continue;
      e.style.fontWeight="bold";
      e.style.whiteSpace="pre-line";
      e.style.height="auto";
      e.style.maxHeight="none";
      e.style.overflow="visible";
      e.style.lineHeight="1.5";
      var p=e.parentNode;
      var sbt=document.getElementById("startBtn");
      if(sbt&&sbt.style.display==="none"){if(c)c.style.display="none";continue;}
      if(c)c.style.display="";
      if(!c){
        var bs=document.querySelectorAll("button");
        for(var j=0;j<bs.length;j++){
          if(bs[j].textContent.indexOf("Начать проверку")>-1){
            s=bs[j];
            c=s.cloneNode(true);
            c.id="statusCloneBtn";
            c.onclick=function(){startScan();};
            break;
          }
        }
      }
      if(c&&s){
        if(c.className!==s.className)c.className=s.className;
        p.style.position="relative";
        c.style.position="absolute";
        c.style.right="24px";
        if(c.parentNode!==p)p.appendChild(c);
        c.style.top=e.offsetTop+"px";
      }
    }
  };
  setInterval(function(){if(!c||!s)return;var sbt=document.getElementById("startBtn");if(sbt&&sbt.style.display==="none"){c.style.display="none";}else{if(c.className!==s.className)c.className=s.className;c.style.display="";}},300);

  /* Кнопка обновления окна */
  function addReload(){
    var bar=document.querySelector(".topbar");
    if(!bar||document.getElementById("reloadBtn"))return;
    var b=document.createElement("button");
    b.id="reloadBtn";
    b.textContent="\u21bb Обновить";
    b.style.cssText="margin-left:12px;padding:10px 20px;border-radius:22px;border:1px solid #8a8371;background:#f5f2ec;color:#4a4436;font-size:13px;cursor:pointer;font-weight:600;";
    b.onmouseenter=function(){b.style.background="#ffffff";};
    b.onmouseleave=function(){b.style.background="#f5f2ec";};
    b.onclick=function(){location.reload();};
    var st=bar.querySelector(".btn-start");
    if(st){bar.insertBefore(b,st);}else{bar.appendChild(b);}
  }
  addReload();
})();

(function(){
if(document.getElementById("howSection"))return;
var st=document.createElement("style");
st.textContent=".howSec{max-width:1100px;margin:44px auto;padding:0 8px}.howSec h2{font-size:28px;color:#1f1d18;margin:0 0 18px}.howStep{display:flex;gap:14px;margin:16px 0;align-items:flex-start}.howNum{background:#3e7a2e;color:#fff;border-radius:50%;min-width:34px;height:34px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:16px}.howStep div{color:#4a4436;font-size:15px;line-height:1.5}.featGrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}.featCard{background:#f5f2ec;border-radius:14px;padding:16px 18px}.featCard b{color:#1f1d18;font-size:15px}.featCard p{margin:6px 0 0;color:#6d6656;font-size:14px;line-height:1.45}";
document.head.appendChild(st);
var how=document.createElement("div");
how.id="howSection";how.className="howSec";
how.innerHTML="<h2>Как это работает</h2>"
+"<div class=howStep><div class=howNum>1</div><div><b>Выберите папки или файлы.</b> Можно несколько сразу — хоть целиком диск с фотографиями.</div></div>"
+"<div class=howStep><div class=howNum>2</div><div><b>Нажмите «Начать проверку».</b> Программа пройдёт по файлам и найдёт совпадения. Видно прогресс, скан можно прервать кнопкой «Отменить».</div></div>"
+"<div class=howStep><div class=howNum>3</div><div><b>Уберите лишнее.</b> Совпадения показаны группами, лишнее уходит в корзину Windows — оттуда можно вернуть, если передумали.</div></div>";
document.body.appendChild(how);
var f=document.createElement("div");
f.id="featSection";f.className="howSec";
f.innerHTML="<h2>Возможности</h2><div class=featGrid>"
+"<div class=featCard><b>Точные копии</b><p>Находит файлы-дубликаты: фото, видео, документы и прочее. Имя папки не важно — совпадение ищется по содержимому файла.</p></div>"
+"<div class=featCard><b>Похожие фотографии</b><p>Отдельный поиск кадров, снятых подряд или с разницей в кадре: ракурс один, а ценен снимок один.</p></div>"
+"<div class=featCard><b>Группы и сравнение</b><p>Совпавшие файлы показаны группами — внутри группы всё видно рядом, легко выбрать, что оставить.</p></div>"
+"<div class=featCard><b>Освобождение места</b><p>После проверки программа показывает, сколько гигабайт можно вернуть, и удаляет только отмеченное.</p></div>"
+"<div class=featCard><b>Безопасность</b><p>Файлы проверяются только на вашем устройстве и никуда не отправляются; удаление — в корзину, а не мимо неё.</p></div>"
+"<div class=featCard><b>Простота</b><p>Без кодов и сложных слов: три кнопки, понятные группы, честные цифры.</p></div>"
+"</div>";
document.body.appendChild(f);
})();

(function(){
if(!document.getElementById("supSection")){
var s=document.createElement("div");
s.id="supSection";s.className="howSec";
s.innerHTML="<h2>Поддержка</h2>"
+"<div class=howStep><div class=howNum>&#10003;</div><div><b>Ничего не удаляется без вашего решения.</b> Программа только находит совпадения — удаляется лишь то, что вы отметили сами.</div></div>"
+"<div class=howStep><div class=howNum>&#10003;</div><div><b>Удалённое можно вернуть.</b> Лишние файлы уходят в корзину Windows — оттуда можно восстановить, если передумали.</div></div>"
+"<div class=howStep><div class=howNum>&#10003;</div><div><b>Если что-то зависло.</b> Остановите проверку кнопкой «Отменить», а если окно ведёт себя странно — нажмите «⟳ Обновить» вверху.</div></div>"
+"<div class=howStep><div class=howNum>&#10003;</div><div><b>Ваши файлы никуда не уходят.</b> Проверка идёт только на этом устройстве, интернет не нужен.</div></div>";
document.body.appendChild(s);
}
var st=document.createElement("style");
st.textContent="header nav a,header nav div,header nav span{font-weight:700}";
document.head.appendChild(st);
function go(id){var s=document.getElementById(id);if(s)s.scrollIntoView({behavior:"smooth"});}
var ms=document.querySelectorAll("a,div,span");
for(var i=0;i<ms.length;i++){
  var x=ms[i];
  if(x.children&&x.children.length>0)continue;
  var t=(x.textContent||"").trim();
  if(t==="Для дома"||t==="Для работы"){
    var el=x.closest?(x.closest("a")||x):x;
    if(el.parentNode)el.parentNode.removeChild(el);
    continue;
  }
  if(t==="Возможности"){x.style.cursor="pointer";x.onclick=function(ev){if(ev&&ev.preventDefault)ev.preventDefault();go("featSection");};}
  if(t==="Как это работает"){x.style.cursor="pointer";x.onclick=function(ev){if(ev&&ev.preventDefault)ev.preventDefault();go("howSection");};}
  if(t==="Поддержка"){x.style.cursor="pointer";x.onclick=function(ev){if(ev&&ev.preventDefault)ev.preventDefault();go("supSection");};}
}
})();

(function(){
if(!document.getElementById("dublLogo")){
var svg='<svg id="dublLogo" width="34" height="34" viewBox="0 0 48 48" style="vertical-align:middle;margin-right:8px">'
+'<rect x="4" y="10" width="28" height="30" rx="5" fill="#dfe8d4" transform="rotate(-8 18 25)"/>'
+'<rect x="16" y="8" width="28" height="32" rx="5" fill="#ffffff" stroke="#3e7a2e" stroke-width="2"/>'
+'<circle cx="30" cy="23" r="8" fill="#3e7a2e"/>'
+'<path d="M26 23l3 3 5-7" stroke="#ffffff" stroke-width="2.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
+'</svg>';
var es=document.querySelectorAll("span,div,a,b");
for(var i=0;i<es.length;i++){
  if((es[i].textContent||"").trim()==="\u0414\u0443\u0431\u043b\u044c AI"){es[i].insertAdjacentHTML("beforebegin",svg);break;}
}
var fav=document.createElement("link");
fav.rel="icon";
fav.href="data:image/svg+xml,"+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect x="4" y="10" width="28" height="30" rx="5" fill="#dfe8d4"/><rect x="16" y="8" width="28" height="32" rx="5" fill="#fff" stroke="#3e7a2e" stroke-width="2"/><circle cx="30" cy="23" r="8" fill="#3e7a2e"/><path d="M26 23l3 3 5-7" stroke="#fff" stroke-width="2.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>');
document.head.appendChild(fav);
}
if(!window.alert.__dubl){
  window.alert.__dubl=true;
  window.alert=function(msg){
    var t=document.getElementById("dublToast");
    if(!t){
      t=document.createElement("div");
      t.id="dublToast";
      t.style.cssText="position:fixed;left:50%;bottom:26px;transform:translateX(-50%);background:#2b2b26;color:#fff;padding:10px 18px;border-radius:10px;font-size:14px;z-index:99999;box-shadow:0 4px 14px rgba(0,0,0,.25);transition:opacity .4s;opacity:0";
      document.body.appendChild(t);
    }
    t.textContent=msg||"";
    t.style.opacity="1";
    clearTimeout(t._h);
    t._h=setTimeout(function(){t.style.opacity="0";},3500);
  };
}
})();

/* Автоправка галочек удалена: выбор оригинала и копий теперь
   полностью делает main.py (is_original) и index.html. */

