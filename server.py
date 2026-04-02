<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Login · Creador de diagramas</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{min-height:100vh;display:flex;align-items:center;justify-content:center;
  font-family:'Helvetica Neue',Helvetica,Arial,sans-serif;background:#2a2b2e;color:#e8e8e8}
.login-box{background:#333438;border:1px solid #3e3f43;border-radius:16px;padding:40px;width:360px;max-width:calc(100vw - 32px);text-align:center}
.login-box h1{font-size:20px;font-weight:600;color:#f5f5f5;margin-bottom:6px}
.login-box .sub{color:#8b8b8e;font-size:13px;margin-bottom:28px}
.login-box input{width:100%;background:#2a2b2e;border:1px solid #3e3f43;border-radius:8px;padding:12px 16px;
  font-size:14px;font-family:inherit;color:#e8e8e8;outline:none;margin-bottom:12px;transition:border-color .2s}
.login-box input:focus{border-color:#a78bfa}
.login-box input::placeholder{color:#6b6b6e}
.login-box button{width:100%;background:#a78bfa;color:#1a1a1a;border:none;border-radius:8px;padding:12px;
  font-size:14px;font-weight:600;font-family:inherit;cursor:pointer;transition:all .2s;margin-top:4px}
.login-box button:hover{filter:brightness(1.1)}
.error{color:#f87171;font-size:12px;margin-bottom:12px;display:none}
.logo{margin-bottom:20px}
.logo img{height:28px;filter:brightness(0) saturate(100%) invert(26%) sepia(60%) saturate(4500%) hue-rotate(258deg) brightness(85%) contrast(95%)}
</style>
</head>
<body>
<div class="login-box">
  <div class="logo"><img src="https://linkup.ar/images/linkup-white.svg" alt="LinkUp"></div>
  <h1>Creador de diagramas</h1>
  <div class="sub">Iniciá sesión para continuar</div>
  <div class="error" id="error"></div>
  <input type="text" id="user" placeholder="Usuario" autocomplete="username">
  <input type="password" id="pass" placeholder="Contraseña" autocomplete="current-password">
  <button onclick="doLogin()">Entrar</button>
</div>
<script>
const err=document.getElementById('error');
document.getElementById('pass').onkeydown=e=>{if(e.key==='Enter')doLogin();};
document.getElementById('user').focus();
async function doLogin(){
  err.style.display='none';
  const user=document.getElementById('user').value.trim();
  const pass=document.getElementById('pass').value;
  if(!user||!pass){err.textContent='Completá ambos campos';err.style.display='block';return;}
  const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({user,pass})});
  const d=await r.json();
  if(d.ok) window.location.href='/';
  else{err.textContent=d.error||'Error';err.style.display='block';}
}
</script>
</body>
</html>