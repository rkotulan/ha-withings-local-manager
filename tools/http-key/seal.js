// The insecure-context API only provides getRandomValues. Supply the OAEP
// seed explicitly, so a failed browser RNG always stops the operation.
import forge from "node-forge/lib/forge.js";
import "node-forge/lib/rsa.js";
import asn1 from "node-forge/lib/asn1.js";
import sha256 from "node-forge/lib/sha256.js";

export function seal(spki, bytes) {
  const key = forge.pki.publicKeyFromAsn1(asn1.fromDer(atob(spki)));
  if (key.n.bitLength() !== 2048 || key.e.toString() !== "65537")
    throw new Error("Unexpected manager key");
  const random = window.crypto.getRandomValues(new Uint8Array(32));
  try {
    return btoa(key.encrypt(String.fromCharCode(...bytes), "RSA-OAEP", {
      md: sha256.create(),
      mgf1: { md: sha256.create() },
      seed: String.fromCharCode(...random),
    }));
  } finally {
    random.fill(0);
  }
}
