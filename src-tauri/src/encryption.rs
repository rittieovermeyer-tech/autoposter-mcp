use aes_gcm::{
    aead::{Aead, KeyInit},
    Aes256Gcm, Nonce
};
use keyring::Entry;
use rand::RngCore;
use std::error::Error;
use sha2::{Sha256, Digest};
use hmac::{Hmac, Mac};

type HmacSha256 = Hmac<Sha256>;

const SERVICE_NAME: &str = "ate-lite";
const KEY_NAME: &str = "master-key";

/// Generate a hardware fingerprint UUID using local MAC address and CPU details
pub fn get_device_uuid() -> String {
    let mut hasher = Sha256::new();
    
    // 1. Append MAC Address
    if let Ok(Some(mac)) = mac_address::get_mac_address() {
        hasher.update(mac.to_string().as_bytes());
    } else {
        hasher.update(b"fallback-mac-address");
    }

    // 2. Append System CPU details via sysinfo
    let mut sys = sysinfo::System::new();
    sys.refresh_cpu();
    for cpu in sys.cpus() {
        hasher.update(cpu.brand().as_bytes());
    }
    
    // Produce SHA-256 hash string
    let result = hasher.finalize();
    hex::encode(result)
}

/// Retrieve or generate the master key inside the OS Keychain / Keyring
fn get_or_create_master_key() -> Result<[u8; 32], Box<dyn Error>> {
    let entry = Entry::new(SERVICE_NAME, KEY_NAME)?;
    
    match entry.get_password() {
        Ok(password_hex) => {
            let bytes = hex::decode(password_hex)?;
            let mut key = [0u8; 32];
            if bytes.len() == 32 {
                key.copy_from_slice(&bytes);
                Ok(key)
            } else {
                Err("Keyring stored key has invalid size".into())
            }
        }
        Err(keyring::Error::NoEntry) => {
            // Generate a fresh random 32-byte key
            let mut key = [0u8; 32];
            rand::thread_rng().fill_bytes(&mut key);
            let password_hex = hex::encode(key);
            entry.set_password(&password_hex)?;
            Ok(key)
        }
        Err(e) => Err(Box::new(e))
    }
}

/// Encrypt text using AES-GCM-256 with the Keyring master key
pub fn encrypt_data(plaintext: &str) -> Result<String, Box<dyn Error>> {
    let key_bytes = get_or_create_master_key()?;
    let key = aes_gcm::Key::<Aes256Gcm>::from_slice(&key_bytes);
    let cipher = Aes256Gcm::new(key);
    
    // Generate a unique 96-bit (12-byte) nonce
    let mut nonce_bytes = [0u8; 12];
    rand::thread_rng().fill_bytes(&mut nonce_bytes);
    let nonce = Nonce::from_slice(&nonce_bytes);
    
    // Encrypt
    let ciphertext = cipher.encrypt(nonce, plaintext.as_bytes())
        .map_err(|e| format!("Encryption error: {:?}", e))?;
        
    // Combine nonce + ciphertext
    let mut payload = nonce_bytes.to_vec();
    payload.extend(ciphertext);
    
    Ok(hex::encode(payload))
}

/// Decrypt text using AES-GCM-256 with the Keyring master key
pub fn decrypt_data(ciphertext_hex: &str) -> Result<String, Box<dyn Error>> {
    let key_bytes = get_or_create_master_key()?;
    let key = aes_gcm::Key::<Aes256Gcm>::from_slice(&key_bytes);
    let cipher = Aes256Gcm::new(key);
    
    let payload = hex::decode(ciphertext_hex)?;
    if payload.len() < 12 {
        return Err("Ciphertext too short (missing nonce)".into());
    }
    
    let (nonce_bytes, ciphertext) = payload.split_at(12);
    let nonce = Nonce::from_slice(nonce_bytes);
    
    // Decrypt
    let decrypted_bytes = cipher.decrypt(nonce, ciphertext)
        .map_err(|e| format!("Decryption error: {:?}", e))?;
        
    String::from_utf8(decrypted_bytes).map_err(|e| e.into())
}

/// Verify license signature using HMAC-SHA256 (for offline verification)
pub fn verify_license_signature(signature_hex: &str, message: &str, secret: &str) -> bool {
    let signature_bytes = match hex::decode(signature_hex) {
        Ok(b) => b,
        Err(_) => return false
    };
    
    let mut mac = match <HmacSha256 as hmac::Mac>::new_from_slice(secret.as_bytes()) {
        Ok(m) => m,
        Err(_) => return false
    };
    
    mac.update(message.as_bytes());
    mac.verify_slice(&signature_bytes).is_ok()
}

/// Decrypt ciphertext (hex-encoded, containing 12-byte nonce followed by ciphertext) using AES-256-GCM with a custom key
pub fn decrypt_with_key(ciphertext_hex: &str, custom_key_str: &str) -> Result<String, Box<dyn Error>> {
    let mut hasher = Sha256::new();
    hasher.update(custom_key_str.as_bytes());
    let key_bytes = hasher.finalize();
    
    let key = aes_gcm::Key::<Aes256Gcm>::from_slice(&key_bytes);
    let cipher = Aes256Gcm::new(key);
    
    let payload = hex::decode(ciphertext_hex)?;
    if payload.len() < 12 {
        return Err("Ciphertext too short (missing nonce)".into());
    }
    
    let (nonce_bytes, ciphertext) = payload.split_at(12);
    let nonce = Nonce::from_slice(nonce_bytes);
    
    let decrypted_bytes = cipher.decrypt(nonce, ciphertext)
        .map_err(|e| format!("Decryption error: {:?}", e))?;
        
    String::from_utf8(decrypted_bytes).map_err(|e| e.into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_device_uuid() {
        let uuid = get_device_uuid();
        assert!(!uuid.is_empty());
        assert_eq!(uuid.len(), 64);
    }

    #[test]
    fn test_aes_gcm_encrypt_decrypt() {
        let plaintext = "Hello ATE Lite, testing secure keyring encryption!";
        let ciphertext = encrypt_data(plaintext).expect("Encryption failed");
        let decrypted = decrypt_data(&ciphertext).expect("Decryption failed");
        assert_eq!(plaintext, decrypted);
    }

    #[test]
    fn test_aes_gcm_decrypt_with_key() {
        let custom_key = "AP-PRO-TESTING-KEY";
        let plaintext = "Sensitive automation script goes here!";
        
        let key_bytes = {
            let mut hasher = Sha256::new();
            hasher.update(custom_key.as_bytes());
            hasher.finalize()
        };
        let key = aes_gcm::Key::<Aes256Gcm>::from_slice(&key_bytes);
        let cipher = Aes256Gcm::new(key);
        
        let mut nonce_bytes = [0u8; 12];
        nonce_bytes.copy_from_slice(b"nonce12bytes");
        let nonce = Nonce::from_slice(&nonce_bytes);
        
        let ciphertext_bytes = cipher.encrypt(nonce, plaintext.as_bytes()).expect("Encryption failed");
        let mut payload = nonce_bytes.to_vec();
        payload.extend(ciphertext_bytes);
        let ciphertext_hex = hex::encode(payload);

        let decrypted = decrypt_with_key(&ciphertext_hex, custom_key).expect("Decryption failed");
        assert_eq!(plaintext, decrypted);
    }
}


