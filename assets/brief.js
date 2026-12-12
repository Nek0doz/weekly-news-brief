// Enhance the static pages. Reading, navigation and downloads also work without JS.
const compact = document.querySelector('#compact');
if (compact) {
  const stories = document.querySelectorAll('article details');
  const refresh = () => {
    compact.textContent = document.querySelector('article details[open]') ? '只看标题' : '展开全文';
  };
  compact.hidden = false;
  compact.addEventListener('click', () => {
    const expand = !document.querySelector('article details[open]');
    stories.forEach(story => { story.open = expand; });
    refresh();
  });
  stories.forEach(story => story.addEventListener('toggle', refresh));
  let closed = [];
  window.addEventListener('beforeprint', () => {
    closed = Array.from(stories).filter(story => !story.open);
    closed.forEach(story => { story.open = true; });
  });
  window.addEventListener('afterprint', () => closed.forEach(story => { story.open = false; }));
}

const links = document.querySelectorAll('.directory a[href^="#"]');
if (links.length) {
  const sections = Array.from(links, link => document.querySelector(link.hash));
  let active;
  const markCurrent = () => {
    const current = sections.filter(section => section.getBoundingClientRect().top <= 90).length - 1;
    if (links[current] === active) return;
    if (active) active.removeAttribute('aria-current');
    active = links[current];
    if (active) active.setAttribute('aria-current', 'location');
  };
  markCurrent();
  window.addEventListener('scroll', markCurrent, { passive: true });
}

const search = document.querySelector('#search');
if (search) {
  const issues = document.querySelectorAll('.issue');
  const statusLine = document.querySelector('[role="status"]');
  function filterArchive() {
    const query = search.value.trim().toLowerCase();
    // Legacy source names also contain dates. An ISO month or date selects issues only.
    const byDate = /^\d{4}-\d{1,2}(-\d{0,2})?$/.test(query);
    let count = 0;
    for (const issue of issues) {
      const list = issue.querySelector('ul');
      const all = !query || issue.querySelector('h2').textContent.includes(query);
      let hits = 0;
      if (!all && !byDate) {
        for (const row of list.children) {
          row.hidden = !(row.textContent + ' ' + row.dataset.terms).toLowerCase().includes(query);
          if (!row.hidden) hits++;
        }
      }
      list.hidden = !hits;
      // A highlight can use different wording from the article it summarizes.
      const leads = Array.from(issue.querySelectorAll('.lead'));
      const preview = all ? leads[0] : !hits && !byDate && leads.find(
        lead => lead.textContent.toLowerCase().includes(query)
      );
      leads.forEach(lead => { lead.hidden = lead !== preview; });
      issue.hidden = !preview && !hits;
      if (!issue.hidden) count++;
    }
    statusLine.textContent = count ? '共 ' + count + ' 期' : '没有匹配的简报，请换个关键词。';
  }
  search.hidden = false;
  search.addEventListener('input', filterArchive);
  window.addEventListener('pageshow', filterArchive);
}
