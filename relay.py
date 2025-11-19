from fastapi import FastAPI, Request
from web3 import Web3
from typing import Optional
import requests
import os
import time

app = FastAPI()

# =============================
#  CONFIG ENV VARIABLES
# =============================
RPC_URL = os.getenv("RPC_URL", "")
CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS", "")
CHAIN_ID = int(os.getenv("CHAIN_ID", 11155111))
PRIVATE_KEY = os.getenv("PRIVATE_KEY", "")
PINATA_JWT = os.getenv("PINATA_JWT", "")

# =============================
#  WEB3 INIT
# =============================
w3 = Web3(Web3.HTTPProvider(RPC_URL))

if RPC_URL == "":
    print("⚠️ RPC_URL no configurado. Render lo agregará.")
else:
    print("RPC conectado:", w3.is_connected())

if PRIVATE_KEY:
    account = w3.eth.account.from_key(PRIVATE_KEY)
    print("Cuenta del relayer:", account.address)
else:
    print("⚠️ PRIVATE_KEY no configurada aún")

# =============================
# ABI DEL CONTRATO (storeReading)
# =============================
ABI = [
    {
        "inputs": [
            {"internalType": "string", "name": "deviceId", "type": "string"},
            {"internalType": "int16", "name": "temperatureTimes10", "type": "int16"},
            {"internalType": "uint16", "name": "humidityTimes10", "type": "uint16"},
            {"internalType": "uint256", "name": "timestampMs", "type": "uint256"},
            {"internalType": "string", "name": "cid", "type": "string"}
        ],
        "name": "storeReading",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function"
    }
]

contract = None
if CONTRACT_ADDRESS:
    contract = w3.eth.contract(
        address=Web3.to_checksum_address(CONTRACT_ADDRESS),
        abi=ABI
    )

# =============================
#  PINATA
# =============================
PINATA_URL = "https://api.pinata.cloud/pinning/pinJSONToIPFS"

def subir_a_pinata(data):
    if PINATA_JWT == "":
        print("⚠️ PINATA_JWT vacío, no se sube.")
        return None

    headers = {
        "Authorization": f"Bearer {PINATA_JWT}",
        "Content-Type": "application/json"
    }

    try:
        res = requests.post(PINATA_URL, json=data, headers=headers, timeout=10)
        cid = res.json().get("IpfsHash")
        print("CID:", cid)
        return cid
    except Exception as e:
        print("Error Pinata:", e)
        return None

# =============================
#  RUTAS
# =============================
@app.get("/")
def root():
    return {"status": "ok", "msg": "Relayer funcionando"}

@app.post("/api/lecturas")
async def recibir(req: Request):
    body = await req.json()
    print("Payload recibido:", body)

    # Subir a IPFS
    cid = subir_a_pinata(body)

    # Si no hay contrato o privatekey, terminar aquí
    if not contract or PRIVATE_KEY == "":
        return {"status": "ok", "cid": cid}

    # Preparar tx
    try:
        tx = contract.functions.storeReading(
            body["device_id"],
            int(body["temperature"] * 10),
            int(body["humidity"] * 10),
            int(body["timestamp_ms"]),
            cid if cid else ""
        ).build_transaction({
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
            "gas": 300000,
            "gasPrice": w3.eth.gas_price,
            "chainId": CHAIN_ID
        })

        signed = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)

        return {"status": "ok", "cid": cid, "tx": tx_hash.hex()}

    except Exception as e:
        print("Error tx:", e)
        return {"status": "error", "cid": cid}
