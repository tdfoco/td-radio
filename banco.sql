-- TD LoFi Mobile Radio — Esquema do Supabase (tabelas, RLS e bucket privado)
-- 1. Execute este script inteiro no SQL Editor do Supabase.
-- 2. Em Authentication, desative o cadastro público (Signups).
-- 3. Em Authentication > Users, crie dois usuários: um seu e um para o A71.
-- 4. Depois execute:
--    insert into public.membros select id from auth.users
--    where email in ('voce@exemplo.com', 'a71@exemplo.com');

-- Quem pode mexer na rádio: só os usuários cadastrados aqui.
create table public.membros (user_id uuid primary key references auth.users(id) on delete cascade);
alter table public.membros enable row level security;

create schema if not exists private;
revoke all on schema private from public, anon;
grant usage on schema private to authenticated;

create function private.eh_membro() returns boolean
language sql stable security definer set search_path = ''
as $$ select exists (select 1 from public.membros where user_id = (select auth.uid())) $$;
revoke all on function private.eh_membro() from public, anon;
grant execute on function private.eh_membro() to authenticated;

create table public.cenas (
  id uuid primary key default gen_random_uuid(),
  nome text not null unique check (char_length(nome) between 1 and 60),
  estilo text not null check (char_length(estilo) between 1 and 40),
  fundo_path text,
  efeito text not null default 'nenhum' check (efeito in ('nenhum','chuva','neve','vagalumes','poeira')),
  movimento text not null default 'respirar' check (movimento in ('parado','respirar','flutuar')),
  escurecer int not null default 15 check (escurecer between 0 and 80),
  titulo text check (char_length(titulo) <= 70),
  no_rodizio boolean not null default true
);

create table public.musicas (
  id uuid primary key default gen_random_uuid(),
  titulo text not null,
  estilo text not null,
  path text not null unique,
  licenca text not null check (char_length(licenca) > 0),
  ativa boolean not null default true
);

create table public.agenda (
  id uuid primary key default gen_random_uuid(),
  hora time not null unique,
  cena_id uuid not null references public.cenas(id) on delete cascade
);

create table public.controle (
  id int primary key default 1 check (id = 1),
  ligado boolean not null default false,
  modo text not null default 'manual' check (modo in ('manual','agenda','rodizio')),
  cena_id uuid references public.cenas(id) on delete set null,
  rodizio_min int not null default 60 check (rodizio_min between 5 and 720),
  comando int not null default 0,
  rtmp_url text not null default 'rtmps://a.rtmps.youtube.com/live2',
  yt_key text not null default '',
  nvidia_api_key text not null default '',
  nvidia_model text not null default 'black-forest-labs/flux.1-schnell'
);

create table public.status (
  id int primary key default 1 check (id = 1),
  visto_em timestamptz,
  no_ar_desde timestamptz,
  situacao text not null default 'nunca ligado',
  cena text,
  temperatura numeric,
  bateria int,
  na_tomada boolean,
  reinicios int not null default 0,
  erro text
);

insert into public.cenas (nome, estilo, efeito, titulo) values
  ('Chuva em BH','Chuva','chuva','Chuva em BH'),
  ('Noite de Estudo','Estudo','poeira','Noite de Estudo'),
  ('Café da Manhã','Bossa Lo-Fi','nenhum','Café da Manhã'),
  ('Jazz na Laje','Jazz Hop','vagalumes','Jazz na Laje'),
  ('Sono Profundo','Sono','neve','Sono Profundo'),
  ('Avenida 2h','Synth Noturno','chuva','Avenida, 2 da manhã');

insert into public.controle (cena_id) select id from public.cenas where nome = 'Chuva em BH';
insert into public.status default values;

do $$ declare t text; begin
  foreach t in array array['cenas','musicas','agenda','controle','status'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon', t);
    execute format('grant select, insert, update, delete on public.%I to authenticated', t);
    execute format('create policy membros_tudo on public.%I for all to authenticated
      using ((select private.eh_membro())) with check ((select private.eh_membro()))', t);
  end loop;
end $$;

insert into storage.buckets (id, name, public) values ('midia','midia', false);
create policy midia_membros on storage.objects for all to authenticated
  using (bucket_id = 'midia' and (select private.eh_membro()))
  with check (bucket_id = 'midia' and (select private.eh_membro()));
