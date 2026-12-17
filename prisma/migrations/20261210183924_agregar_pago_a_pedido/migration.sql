/*
  Warnings:

  - A unique constraint covering the columns `[mpOrderId]` on the table `Pedido` will be added. If there are existing duplicate values, this will fail.

*/
-- CreateEnum
CREATE TYPE "EstadoPago" AS ENUM ('PENDIENTE', 'PAGADO');

-- AlterTable
ALTER TABLE "Pedido" ADD COLUMN     "estadoPago" "EstadoPago",
ADD COLUMN     "mpOrderId" TEXT;

-- CreateIndex
CREATE UNIQUE INDEX "Pedido_mpOrderId_key" ON "Pedido"("mpOrderId");
