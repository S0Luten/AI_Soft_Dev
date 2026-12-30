// Explicit Russian cues only. Unrecognised wording stays in the scene description.
const colors={красн:"red",рыж:"orange",бел:"white",черн:"black",син:"blue",голуб:"blue",зелен:"green",розов:"pink",серебрист:"silver",золотист:"golden",фиолетов:"purple",каштанов:"brown",светл:"blonde"};
const nouns=[
  [/эльфийк|эльф[ауы]?($| )/,"elf"],[/эльфийк|девушк|женщин/,"adult woman"],[/мужчин|парень|парня/,"adult man"],
  [/блондин/,"blonde hair"],[/брюнет/,"black hair"],[/рыжеволос/,"orange hair"],
  [/сидит|сидящ/,"sitting"],[/стоит|стоящ/,"standing"],[/лежит|лежащ/,"lying"],[/на корточках/,"squatting"],
  [/улыба/,"smile"],[/кос[ауы]($| )/,"braid"],[/крыл/,"wings"],[/очк(и|ах|ов)/,"glasses"],
  [/шляп|шлпя|шляб/,"hat"],[/капюшон/,"hood"],[/плать/,"dress"],[/куртк/,"jacket"],[/меч($|а|ом| )/,"sword"],
  [/озер/,"lake"],[/пляж/,"beach"],[/лес($|у|ом| )/,"forest"],[/снег/,"snow"],[/дожд/,"rain"],[/ночь|ночью/,"night"],
  [/в полный рост|во весь рост/,"full body"],[/портрет/,"portrait"],[/крупн[а-я]* план/,"close-up"]
];
function parse(text){
  const yes=new Set(),no=new Set();
  for(const match of text.matchAll(/[а-я]+/g)){
    const index=match.index,tail=text.slice(index,index+52);
    const negative=/(?:^| )(?:без|нет|никаких|убери|убрать|не|не нужно|не рисуй|исключи)(?: [а-я]+(?:ой|ого|ых|ей|ую|ые|ый|ая|ое|ий|их))? $/.test(text.slice(0,index));
    const set=negative?no:yes;
    for(const [re,tag] of nouns)if(tail.search(re)===0)set.add(tag);
    const key=Object.keys(colors).find(k=>tail.startsWith(k));
    if(key){
      const what=tail.match(/^[а-я]+? *(волос[а-я]*|глаз[а-я]*|плать[а-я]*|куртк[а-я]*)/);
      if(what)set.add(colors[key]+" "+(/^(глаз)/.test(what[1])?"eyes":/^плать/.test(what[1])?"dress":/^куртк/.test(what[1])?"jacket":"hair"));
    }
  }
  return {yes:[...yes].filter(t=>!no.has(t)),no:[...no]};
}
export function readScene(input){
  const s=input.toLowerCase().replaceAll("ё","е").replaceAll("волосамми","волосами").replaceAll("девшука","девушка").replaceAll("мужична","мужчина").replaceAll("глозами","глазами").replace(/\s+/g," ").trim().slice(0,6000);
  const marker=s.match(/^(.*?) (слева|справа) от (.+)$/);
  const sides=s.match(/^(слева|справа)[ :,—-]+(.+?)[ ,;]+(?:а )?(справа|слева)[ :,—-]+(.+)$/);
  let split;
  if(marker)split=marker[2]==="слева"?[marker[1],marker[3]]:[marker[3],marker[1]];
  else if(sides&&sides[1]!==sides[3])split=sides[1]==="слева"?[sides[2],sides[4]]:[sides[4],sides[2]];
  const regions=split?.map(parse);
  if(!regions?.every(r=>r.yes.some(t=>t.startsWith("adult ")||t==="elf")))return parse(s);
  const shared=new Set(["lake","forest","rain","snow","night","beach","full body","portrait","close-up"]);
  const texts=regions.map(r=>r.yes.filter(t=>!shared.has(t)).join(", "));
  const yes=["two people",...new Set(regions.flatMap(r=>r.yes.filter(t=>shared.has(t))))];
  const no=[...new Set(regions.flatMap(r=>r.no))].filter(t=>!regions.some(r=>r.yes.includes(t)));
  return {yes,no,texts};
}
