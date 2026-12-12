#!/usr/bin/env python3
"""
Retry automático (100% Always Free) para criar a instância Ubuntu `editalfinder`
na Oracle Cloud Infrastructure (OCI) quando a região retorna "Out of host capacity".

Requisitos:
  pip install oci
  Arquivo padrão ~/.oci/config (gerado em Oracle Cloud Console → Profile → API Keys)

Descoberta automática (sem precisar copiar OCIDs manualmente):
  - Compartment raiz: config["tenancy"]
  - Availability Domains da região (ex.: AD-1 em sa-saopaulo-1)
  - Subnet pública `public subnet-editalfinder-vcn` (ou primeira subnet pública)
  - Imagem Canonical Ubuntu 24.04 compatível com cada shape (ARM64 / AMD)
  - Chave pública SSH em ~/Downloads/ssh-key-2026-12-12.key.pub (ou --ssh-pub-key)

Exemplo:
  python Projeto/scripts/oci_retry_instance.py
  python Projeto/scripts/oci_retry_instance.py --interval 90 --include-micro
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import oci
    from oci.core.models import (
        CreateVnicDetails,
        InstanceSourceViaImageDetails,
        LaunchInstanceDetails,
        LaunchInstanceShapeConfigDetails,
    )
    from oci.exceptions import ServiceError
except ImportError:
    print(
        "Erro: pacote oficial 'oci' não instalado.\n"
        "Instale com: pip install oci",
        file=sys.stderr,
    )
    raise SystemExit(1)


# Somente shapes estritamente Always Free-eligible (custo R$ 0)
ALWAYS_FREE_CANDIDATES: List[Dict[str, Any]] = [
    {"label": "Ampere A1.Flex (2 OCPU / 12 GB)", "shape": "VM.Standard.A1.Flex", "ocpus": 2.0, "memory_gb": 12.0},
    {"label": "Ampere A1.Flex (1 OCPU / 6 GB)", "shape": "VM.Standard.A1.Flex", "ocpus": 1.0, "memory_gb": 6.0},
]
MICRO_CANDIDATE: Dict[str, Any] = {
    "label": "AMD E2.1.Micro (1 OCPU / 1 GB)",
    "shape": "VM.Standard.E2.1.Micro",
    "ocpus": None,
    "memory_gb": None,
}


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def find_ssh_public_key(explicit_path: Optional[str]) -> Tuple[Path, str]:
    candidates: List[Path] = []
    if explicit_path:
        candidates.append(Path(explicit_path).expanduser())
    else:
        downloads = Path.home() / "Downloads"
        if downloads.is_dir():
            pubs = sorted(downloads.glob("ssh-key-*.key.pub"), key=lambda p: p.stat().st_mtime, reverse=True)
            candidates.extend(pubs)
        ssh_dir = Path.home() / ".ssh"
        for name in ("id_ed25519.pub", "id_rsa.pub"):
            candidates.append(ssh_dir / name)

    for path in candidates:
        if path.is_file():
            content = path.read_text(encoding="utf-8").strip()
            if content:
                return path, content

    raise SystemExit(
        "Chave pública SSH (.pub) não encontrada.\n"
        "Informe com --ssh-pub-key C:\\caminho\\para\\ssh-key.key.pub"
    )


def find_public_subnet(vnet: oci.core.VirtualNetworkClient, compartment_id: str, explicit_subnet_id: Optional[str]) -> Any:
    if explicit_subnet_id:
        return vnet.get_subnet(explicit_subnet_id).data

    subnets = vnet.list_subnets(compartment_id=compartment_id).data
    public_subnets = [s for s in subnets if not getattr(s, "prohibit_public_ip_on_vnic", True)]
    if not public_subnets:
        raise SystemExit(
            "Nenhuma subnet pública encontrada no compartment. "
            "Crie uma VCN com Internet Connectivity ou informe --subnet-id."
        )

    for s in public_subnets:
        if "editalfinder" in (s.display_name or "").lower():
            return s
    return public_subnets[0]


def find_ubuntu_image(
    compute: oci.core.ComputeClient,
    compartment_id: str,
    shape: str,
    os_version: str = "24.04",
) -> Any:
    for version in (os_version, "22.04"):
        resp = compute.list_images(
            compartment_id=compartment_id,
            operating_system="Canonical Ubuntu",
            operating_system_version=version,
            shape=shape,
            sort_by="TIMECREATED",
            sort_order="DESC",
        )
        # Preferir imagem padrão (não Minimal) se disponível
        images = resp.data or []
        standard = [img for img in images if "minimal" not in (img.display_name or "").lower()]
        if standard:
            return standard[0]
        if images:
            return images[0]
    raise SystemExit(f"Nenhuma imagem Canonical Ubuntu encontrada para o shape {shape}.")


def find_existing_instance(
    compute: oci.core.ComputeClient,
    compartment_id: str,
    display_name: str,
) -> Optional[Any]:
    instances = compute.list_instances(compartment_id=compartment_id, display_name=display_name).data or []
    active = [i for i in instances if i.lifecycle_state not in ("TERMINATED", "TERMINATING")]
    return active[0] if active else None


def fetch_public_ip(
    compute: oci.core.ComputeClient,
    vnet: oci.core.VirtualNetworkClient,
    compartment_id: str,
    instance_id: str,
) -> Optional[str]:
    attachments = compute.list_vnic_attachments(compartment_id=compartment_id, instance_id=instance_id).data or []
    for att in attachments:
        if att.vnic_id:
            vnic = vnet.get_vnic(att.vnic_id).data
            if vnic.public_ip:
                return vnic.public_ip
    return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Tenta criar instância Always Free (R$ 0) na OCI em loop até liberar capacidade."
    )
    parser.add_argument("--config", default="~/.oci/config", help="Caminho do arquivo de configuração OCI (default: ~/.oci/config)")
    parser.add_argument("--profile", default="DEFAULT", help="Profile dentro do ~/.oci/config (default: DEFAULT)")
    parser.add_argument("--name", default="editalfinder", help="Nome da instância (default: editalfinder)")
    parser.add_argument("--compartment-id", default=None, help="OCID do compartment (default: tenancy do config)")
    parser.add_argument("--subnet-id", default=None, help="OCID da subnet pública (default: autodeteccao)")
    parser.add_argument("--ssh-pub-key", default=None, help="Caminho da chave pública SSH (.pub)")
    parser.add_argument("--interval", type=int, default=60, help="Segundos entre rodadas de tentativa (default: 60)")
    parser.add_argument("--max-attempts", type=int, default=0, help="Máximo de rodadas (0 = ilimitado)")
    parser.add_argument("--include-micro", action="store_true", help="Também tentar fallback AMD VM.Standard.E2.1.Micro (1 GB RAM)")
    parser.add_argument("--output-json", default="~/.oci/editalfinder_instance.json", help="Arquivo onde salvar os dados da VM criada")
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.is_file():
        print(
            f"Arquivo de configuração OCI não encontrado em: {config_path}\n\n"
            "Como gerar (1 minuto no painel da Oracle Cloud):\n"
            "  1. Clique no ícone de Perfil (canto superior direito) → My profile\n"
            "  2. Em Resources (esquerda), clique em API keys → Add API key\n"
            "  3. Selecione 'Generate API key pair' → Download private key\n"
            "  4. Clique em Add e copie o bloco [DEFAULT] exibido para ~/.oci/config\n"
            "     ajustando key_file=<caminho da chave privada .pem baixada>\n",
            file=sys.stderr,
        )
        return 2

    config = oci.config.from_file(str(config_path), args.profile)
    oci.config.validate_config(config)

    compartment_id = args.compartment_id or config["tenancy"]
    ssh_pub_path, ssh_pub_key = find_ssh_public_key(args.ssh_pub_key)

    identity = oci.identity.IdentityClient(config)
    compute = oci.core.ComputeClient(config)
    vnet = oci.core.VirtualNetworkClient(config)

    existing = find_existing_instance(compute, compartment_id, args.name)
    if existing:
        ip = fetch_public_ip(compute, vnet, compartment_id, existing.id)
        print(f"[{now_str()}] Instância '{args.name}' já existe (estado: {existing.lifecycle_state}, IP: {ip or 'pendente'}).")
        return 0

    ads = [ad.name for ad in (identity.list_availability_domains(compartment_id).data or [])]
    if not ads:
        raise SystemExit("Nenhum Availability Domain retornado pela OCI.")

    subnet = find_public_subnet(vnet, compartment_id, args.subnet_id)

    candidates = list(ALWAYS_FREE_CANDIDATES)
    if args.include_micro:
        candidates.append(MICRO_CANDIDATE)

    # Resolve imagens Ubuntu compatíveis uma única vez por shape
    image_by_shape: Dict[str, Any] = {}
    for cand in candidates:
        shape = cand["shape"]
        if shape not in image_by_shape:
            image_by_shape[shape] = find_ubuntu_image(compute, compartment_id, shape)

    print(f"[{now_str()}] Iniciando retry OCI Always Free (custo R$ 0)")
    print(f"  Região: {config.get('region')} | ADs: {', '.join(ads)}")
    print(f"  Subnet: {subnet.display_name} ({subnet.id})")
    print(f"  SSH Pub Key: {ssh_pub_path}")
    for cand in candidates:
        img = image_by_shape[cand["shape"]]
        print(f"  Candidato: {cand['label']} → {img.display_name}")
    print(f"  Intervalo: {args.interval}s (Ctrl+C para parar)\n")

    attempt = 0
    backoff = args.interval
    while True:
        attempt += 1
        if args.max_attempts and attempt > args.max_attempts:
            print(f"[{now_str()}] Limite de {args.max_attempts} rodadas atingido sem vaga disponível.")
            return 1

        rate_limited = False
        for ad in ads:
            for cand in candidates:
                shape = cand["shape"]
                img = image_by_shape[shape]
                shape_cfg = None
                if cand["ocpus"] is not None:
                    shape_cfg = LaunchInstanceShapeConfigDetails(
                        ocpus=cand["ocpus"],
                        memory_in_gbs=cand["memory_gb"],
                    )

                details = LaunchInstanceDetails(
                    availability_domain=ad,
                    compartment_id=compartment_id,
                    display_name=args.name,
                    shape=shape,
                    shape_config=shape_cfg,
                    create_vnic_details=CreateVnicDetails(
                        subnet_id=subnet.id,
                        assign_public_ip=True,
                    ),
                    source_details=InstanceSourceViaImageDetails(
                        source_type="image",
                        image_id=img.id,
                        boot_volume_size_in_gbs=50,
                    ),
                    metadata={"ssh_authorized_keys": ssh_pub_key},
                )

                try:
                    print(f"[{now_str()}] Rodada #{attempt} — tentando {cand['label']} em {ad}...")
                    resp = compute.launch_instance(details)
                    instance = resp.data
                    print(f"[{now_str()}] SUCESSO! Instância criada: {instance.id}")
                    print(f"[{now_str()}] Aguardando estado RUNNING e atribuição de IP público...")

                    oci.wait_until(
                        compute,
                        compute.get_instance(instance.id),
                        "lifecycle_state",
                        "RUNNING",
                        max_wait_seconds=300,
                    )
                    public_ip = fetch_public_ip(compute, vnet, compartment_id, instance.id)

                    result = {
                        "created_at": now_str(),
                        "display_name": args.name,
                        "instance_id": instance.id,
                        "region": config.get("region"),
                        "availability_domain": ad,
                        "shape": shape,
                        "ocpus": cand["ocpus"],
                        "memory_gb": cand["memory_gb"],
                        "image": img.display_name,
                        "public_ip": public_ip,
                        "username": "ubuntu",
                        "ssh_pub_key": str(ssh_pub_path),
                    }
                    out_path = Path(args.output_json).expanduser()
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

                    print("\n=== INSTÂNCIA PRONTA ===")
                    print(f"IP público : {public_ip}")
                    print(f"Usuário SSH: ubuntu")
                    print(f"Shape      : {cand['label']}")
                    print(f"Salvo em   : {out_path}")
                    return 0

                except ServiceError as exc:
                    msg = (exc.message or "").strip()
                    if exc.status == 429 or "TooManyRequests" in (exc.code or ""):
                        rate_limited = True
                        print(f"[{now_str()}]   Rate limit (429): {msg}")
                        break
                    if "Out of host capacity" in msg or "Out of capacity" in msg:
                        print(f"[{now_str()}]   Sem capacidade ({cand['label']}): {msg}")
                        continue
                    print(f"[{now_str()}]   Erro OCI ({exc.status} {exc.code}): {msg}", file=sys.stderr)
                    return 1
            if rate_limited:
                break

        sleep_sec = min(backoff * 2, 300) if rate_limited else args.interval
        backoff = sleep_sec
        print(f"[{now_str()}] Aguardando {sleep_sec}s para próxima rodada...\n")
        try:
            time.sleep(sleep_sec)
        except KeyboardInterrupt:
            print(f"\n[{now_str()}] Interrompido pelo usuário.")
            return 130


if __name__ == "__main__":
    raise SystemExit(main())
