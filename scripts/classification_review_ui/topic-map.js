/* Topic geometry is shared with Agent2Topic. Only approved aggregates enter this board. */
function createTopicBoard({el,node,unit,ko,grouping,onSelect}) {
  const marks = createProjectMarks();
  const map = el("topicMap");
  let mode = "mapView", plots = [], active;
  function clear() { plots=[]; active=null; }
  function parts(item) {
    return item.group_id != null || item.project_id ? [item.topic] : item.topic.split("/");
  }
  function representative(parent, item) {
    const lead = item.representative;
    if (!lead) return;
    const detail = node("small","representative",(ko ? "대표 · " : "Highlight · ") + lead.topic);
    detail.title = detail.textContent + " · " + unit(lead.active_days,"dayUnit") + " · " + unit(lead.record_count,"recordUnit");
    parent.append(detail);
  }
  function decorate(parent,item) {
    const identity = grouping.decorate(item);
    marks.tone(parent,identity);
    const badge = node("span","topic-badge");
    marks.mark(badge,identity);
    parent.prepend(badge);
  }
  function highlight(selected) {
    active = selected;
    for (const g of plots) {
      g.row.setAttribute("aria-pressed",String(g.item===active));
      g.tile?.setAttribute("aria-pressed",String(g.item===active));
    }
  }
  function wire(b,g) {
    b.title = g.label;
    b.setAttribute("aria-label",g.label);
    b.setAttribute("aria-pressed",String(g.item===active));
    b.onclick = () => onSelect(g.item);
    b.onfocus = b.onpointerenter = () => {
      g.row.classList.add("lit");
      g.tile?.classList.add("lit");
    };
    b.onblur = b.onpointerleave = () => {
      g.row.classList.remove("lit");
      g.tile?.classList.remove("lit");
    };
  }
  function tile(g,x,y,w,h) {
    const card = mode==="cardView";
    const b = g.tile = node("button","topic-tile");
    if (!card) Object.assign(b.style,{left:x+"px",top:y+"px",width:w+"px",height:h+"px"});
    wire(b,g);
    const name = node("strong","tile-name",parts(g.item).pop());
    decorate(b,g.item);
    if (card || (w>=96 && h>=64)) b.append(name);
    if (card || (w>=100 && h>=90)) {
      const amount=node("strong","tile-share",g.share);
      amount.append(node("small",null,g.quantity));
      b.append(amount);
    }
    if (card || (w>=176 && h>=158)) {
      b.classList.add("roomy");
      const path = parts(g.item).slice(0,-1).join(" / ");
      if (path) b.append(node("small","tile-parent",path));
      representative(b,g.item);
      const spark = node("span","tile-spark");
      const series = Object.values(g.item[el("area").value === "primary_count" ? "primary_counts" : "active_day_counts"]);
      const high = Math.max(1,...series);
      for (const count of series) {
        const bar=node("i");
        bar.style.height=(100*count/high)+"%";
        spark.append(bar);
      }
      b.append(spark);
    }
    map.append(b);
  }
  function draw() {
    if (!plots.length || mode==="listView") return;
    map.replaceChildren();
    if (mode==="cardView") {
      plots.forEach(g=>tile(g));
      return;
    }
    const {width,height}=map.getBoundingClientRect();
    if (!width || !height) return;
    layoutTopicMap(plots.filter(g=>g.count>0),0,0,width,height,tile);
    for (const b of map.children) {
      const overflows = () => b.scrollHeight > b.clientHeight + 1 || b.scrollWidth > b.clientWidth + 1;
      // Keep the topic readable before falling back to just the icon on tiny tiles.
      if (overflows()) b.querySelector(".tile-spark")?.remove();
      if (overflows()) b.querySelector(".representative")?.remove();
      if (overflows()) b.querySelector(".tile-share")?.remove();
      if (overflows()) {
        b.classList.add("tiny");
        b.replaceChildren(b.firstChild);
      }
    }
  }
  if (window.ResizeObserver) new ResizeObserver(draw).observe(map);
  else window.addEventListener("resize",draw);
  function render(data,selected) {
    const list=mode==="listView", cards=mode==="cardView";
    const metric=el("area").value, days=metric==="active_days";
    const total=data.topics.reduce((n,item)=>n+item[metric],0);
    el("topicBoard").hidden = list;
    el("topicRows").hidden = !list;
    el("directory").hidden = cards;
    el("area").hidden = list;
    el("moreTopics").hidden = !list;
    el("ranking").querySelector("h2").textContent=t(list ? "ranking":"mapHeading")+" · "+data.topic_count;
    el("ranking").querySelector(".caption").textContent=t(list?"rankHint":days?"dayHint":"mapHint");
    el("shareLabel").textContent = days ? t("byDays") : t("byPrimary");
    for(const b of el("display").children) b.setAttribute("aria-pressed",String(b.id===mode));
    clear();
    el("mapRows").replaceChildren();
    map.replaceChildren();
    if(list) return false;
    grouping.labels(data.topic_count,false,days);
    active=selected;
    el("topicBoard").classList.toggle("cards",cards);
    const sorted = [...data.topics].sort((a,b)=>b[metric]-a[metric]);
    plots=sorted.map((item,i)=>{
      const count=item[metric], share=(100*count/total).toFixed(1)+"%";
      const quantity=unit(count,days?"dayUnit":"recordUnit");
      const row=node("button","topic-index");
      const label=item.topic+" · "+quantity+" · "+share+(item.representative ? " · "+item.representative.topic : "");
      const g={item,count,share,quantity,row,label};
      decorate(row,item);
      row.prepend(node("small",null,String(i+1).padStart(2,"0")));
      const name = node("span","topic-index-label");
      name.append(node("span","topic-index-name",parts(item).pop()));
      representative(name,item);
      row.append(name,node("b",null,share));
      wire(row,g);
      el("mapRows").append(row);
      return g;
    });
    draw();
    return true;
  }
  return {render, clear, highlight, decorate, parts, representative, view:id=>{mode=id;}};
}
