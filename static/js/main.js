async function searchProviders() {
  const query = document.getElementById("searchBox").value;
  const res = await fetch(`/providers?q=${encodeURIComponent(query)}`);
  const data = await res.json();
  const container = document.getElementById("providers");
  container.innerHTML = "";

  data.forEach((p) => {
    const card = document.createElement("div");
    card.className = "provider-card";
    card.innerHTML = `
      <h3>${p.user.name}</h3>
      <p>${p.bio || ""}</p>
      <p><strong>Location:</strong> ${p.location}</p>
      <p>⭐ ${p.rating_avg.toFixed(1)} (${p.rating_count})</p>
    `;
    container.appendChild(card);
  });
}
