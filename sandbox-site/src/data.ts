export type Category = "Keyboards" | "Audio" | "Displays" | "Accessories";

export interface Product {
  id: string;
  name: string;
  price: number;
  category: Category;
  emoji: string;
}

export const CATEGORIES: Category[] = ["Keyboards", "Audio", "Displays", "Accessories"];

export const PRODUCTS: Product[] = [
  { id: "p01", name: "Wireless Mechanical Keyboard", price: 120, category: "Keyboards", emoji: "⌨️" },
  { id: "p02", name: "Low-Profile Keyboard", price: 89, category: "Keyboards", emoji: "⌨️" },
  { id: "p03", name: "Ergonomic Split Keyboard", price: 199, category: "Keyboards", emoji: "⌨️" },
  { id: "p04", name: "Noise Cancelling Headphones", price: 249, category: "Audio", emoji: "🎧" },
  { id: "p05", name: "Wireless Earbuds", price: 129, category: "Audio", emoji: "🎧" },
  { id: "p06", name: "USB Condenser Microphone", price: 99, category: "Audio", emoji: "🎙️" },
  { id: "p07", name: "27-inch 4K Monitor", price: 399, category: "Displays", emoji: "🖥️" },
  { id: "p08", name: "Portable USB-C Monitor", price: 179, category: "Displays", emoji: "🖥️" },
  { id: "p09", name: "34-inch Ultrawide Monitor", price: 549, category: "Displays", emoji: "🖥️" },
  { id: "p10", name: "Wireless Mouse", price: 49, category: "Accessories", emoji: "🖱️" },
  { id: "p11", name: "USB-C Hub 7-in-1", price: 59, category: "Accessories", emoji: "🔌" },
  { id: "p12", name: "Laptop Stand", price: 39, category: "Accessories", emoji: "💻" },
];

export const findProduct = (id: string) => PRODUCTS.find((p) => p.id === id);
