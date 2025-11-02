function showRegister() {
  document.getElementById("register").classList.toggle("hidden");
}

async function login() {
  const email = document.getElementById("email").value;
  const password = document.getElementById("password").value;
  const res = await fetch("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });

  const data = await res.json();
  if (res.ok) {
    localStorage.setItem("token", data.access_token);
    localStorage.setItem("user", JSON.stringify(data.user));
    window.location.href = "/dashboard";
  } else {
    alert(data.msg);
  }
}

async function register() {
  const name = document.getElementById("name").value;
  const email = document.getElementById("regEmail").value;
  const password = document.getElementById("regPassword").value;
  const is_provider = document.getElementById("isProvider").checked;

  const res = await fetch("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, email, password, is_provider }),
  });

  const data = await res.json();
  if (res.ok) {
    alert("Registration successful! You can now log in.");
    location.reload();
  } else {
    alert(data.msg);
  }
}
