/** Small stand-ins for what browsers from before 2022 don't have. Runs before everything else on the page, and does nothing in newer ones. */
export const OLD_BROWSERS_SCRIPT = `(function(){
function add(on,name,fn){if(!on[name])Object.defineProperty(on,name,{value:fn,writable:true,configurable:true})}
function at(i){i=Math.trunc(i)||0;return this[i<0?this.length+i:i]}
add(Object,"hasOwn",function(o,k){return Object.prototype.hasOwnProperty.call(o,k)});
add(Array.prototype,"at",at);
add(String.prototype,"at",at);
add(String.prototype,"replaceAll",function(a,b){return a instanceof RegExp?this.replace(a,b):this.split(a).join(b)});
if(window.AbortSignal)add(AbortSignal,"timeout",function(ms){var c=new AbortController();setTimeout(function(){c.abort()},ms);return c.signal});
})()`;
