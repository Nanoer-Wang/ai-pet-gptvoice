package com.nanoer.petgarden;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import javax.crypto.Cipher;
import javax.crypto.spec.*;

/** One authenticated request per connection. No service discovery or stored code. */
final class PetRelay {
    static String exchange(String host,String code,String message,int port) throws Exception {
        if (!host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}") || !code.matches("[A-Z2-7]{20}"))
            throw new IOException("Invalid address or pairing code");
        InetAddress address=InetAddress.getByName(host);
        if(!address.isSiteLocalAddress()&&!address.isLoopbackAddress())throw new IOException("Not local");
        SecretKeySpec key=new SecretKeySpec(MessageDigest.getInstance("SHA-256")
                .digest(code.getBytes(StandardCharsets.US_ASCII)),"AES");
        byte[] raw=message.getBytes(StandardCharsets.UTF_8);
        if(raw.length>2000000-28)throw new IOException("Save too large");
        try(Socket s=new Socket()){
            s.connect(new InetSocketAddress(address,port),4000);
            s.setSoTimeout(8000);
            DataInputStream in=new DataInputStream(s.getInputStream());
            DataOutputStream out=new DataOutputStream(s.getOutputStream());
            byte[] challenge=new byte[24],iv=new byte[12];
            in.readFully(challenge);
            new SecureRandom().nextBytes(iv);
            Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE,key,new GCMParameterSpec(128,iv));
            cipher.updateAAD("phone".getBytes(StandardCharsets.US_ASCII));
            cipher.updateAAD(challenge);
            byte[] packet=cipher.doFinal(raw);
            out.writeInt(12+packet.length);
            out.write(iv);
            out.write(packet);
            out.flush();
            int n=in.readInt();
            if(n<28||n>2000000)throw new IOException("Invalid reply");
            in.readFully(iv);
            packet=new byte[n-12];
            in.readFully(packet);
            cipher.init(Cipher.DECRYPT_MODE,key,new GCMParameterSpec(128,iv));
            cipher.updateAAD("pc".getBytes(StandardCharsets.US_ASCII));
            cipher.updateAAD(challenge);
            return new String(cipher.doFinal(packet),StandardCharsets.UTF_8);
        }
    }
}
